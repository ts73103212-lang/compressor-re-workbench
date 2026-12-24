"""同梱サンプルを作る（写真は 3D モデルから描いた合成画像）。使い方: python tools/make_samples.py recip"""
import io, os, sys, tempfile, time
os.environ["CRWB_DATA"] = os.environ.get("CRWB_SAMPLE_TMP") or tempfile.mkdtemp()
import cv2
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def photo(t, v, eye, seed, w=2000, h=1500, f35=35):
    """床と壁のある場所で撮ったような合成写真（EXIF に焦点距離を入れる）"""
    from PIL import Image
    from crwb.geom import fine_mesh
    from crwb.render import intrinsics, look_at, raster
    m = fine_mesh(t, v)
    V, T = m["v"].astype(float), m["t"]
    c, d = (V.min(0) + V.max(0)) / 2, np.linalg.norm(np.ptp(V, axis=0))
    R, tt = look_at(c + np.array(eye) * d, c + np.array([.02, .03, 0]) * d)
    f = f35 / 43.2666 * np.hypot(w, h)
    rng = np.random.default_rng(seed)
    g = d * 2.6
    z0 = V[:, 2].min() - .5
    n = 26
    G = np.array([[c[0] + (i / n - .5) * 2 * g, c[1] + (j / n - .5) * 2 * g, z0] for j in range(n + 1) for i in range(n + 1)])
    q = np.array([[j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i] for j in range(n) for i in range(n)])
    F = np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    fc = np.repeat((.60 + .03 * rng.standard_normal(n * n))[:, None], 3, 1) * [.93, .98, 1.0]
    X = np.vstack([V, G])
    C = np.vstack([np.tile([.40, .47, .50], (len(T), 1)), np.tile(fc, (2, 1))])
    bg = np.linspace(176, 206, h)[:, None, None] * np.ones((h, w, 3)) * [1.0, .99, .97]
    im, _ = raster(X, np.vstack([T, F + len(V)]), C, intrinsics(f, w, h), R, tt, w, h, bg.astype("f4"), spec=.18, amb=.42)
    im = cv2.GaussianBlur(im, (0, 0), 1.0) + rng.normal(0, 3.2, im.shape)
    o = Image.fromarray(cv2.cvtColor(np.clip(im, 0, 255).astype("u1"), cv2.COLOR_BGR2RGB))
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = "合成画像".encode("ascii", "ignore").decode() or "Synthetic", "Rendered"
    ex.get_ifd(0x8769)[0xA405] = f35
    b = io.BytesIO()
    o.save(b, "JPEG", quality=93, exif=ex)
    return b.getvalue(), cv2.Rodrigues(R)[0].ravel(), tt, f


if __name__ == "__main__":
    from fastapi.testclient import TestClient
    from crwb import app as A, store
    from crwb.core import REGISTRY
    from crwb.geom import sample_surface, fine_mesh
    from crwb.draw import export, sheet
    kind = sys.argv[1]
    with TestClient(A.app) as c:
        def ok(r):
            assert r.status_code == 200, r.text[:500]
            return r.json()

        def job(j, t=400):
            t0 = time.time()
            while True:
                r = ok(c.get(f"/api/jobs/{j['id']}"))
                if r["state"] not in ("queued", "running"):
                    assert r["state"] == "done", r
                    print(f"  {r['label']} {r['sec']} 秒", flush=True)
                    return r["result"]
                assert time.time() - t0 < t, r
                time.sleep(.3)
        U = dict(recip="unit_recip", turbo="unit_turbo", screw="unit_screw")[kind]
        from crwb.samples import LIST
        pid = ok(c.post("/api/projects", json=dict(name="サンプル " + LIST[kind][0], unit=U)))["id"]
        u = f"/api/p/{pid}"
        ok(c.post(u + "/info", json=dict(info=dict(no=dict(recip="RC-1001", turbo="TB-2001", screw="SC-3001")[kind], customer="（サンプル）"))))
        s = ok(c.get(u))
        ph = {"recip": ("cyl1", "cylinder", dict(B=228.0, fo=360.0, ft=34.0, hn=270.0), ["B", "H", "ft", "pcd", "hn", "dh"], ["nb"], "fo"), "turbo": ("imp1", "impeller", dict(b2=16.5, beta2=33.0), ["b2", "Lz", "D1s", "D1h", "beta2"], ["Z"], "D2")}.get(kind)
        if ph:
            iid, t, chg, keys, ints, ref = ph
            base = REGISTRY[t].clean({k: s["V"][iid][k] for k in REGISTRY[t].defaults()})
            truth = REGISTRY[t].clean({**base, **chg})
            for i, e in enumerate([(1.0, -1.1, .8), (-.9, -1.0, 1.0)]):
                b, r, tt, f = photo(t, truth, e, i)
                s = ok(c.post(u + "/photos", data=dict(iid=iid), files=[("files", (f"合成写真_{i + 1}.jpg", b, "image/jpeg"))]))
            for i, q in enumerate(s["photos"]):
                h, w = q["h"], q["w"]
                r = job(ok(c.post(f"{u}/photo/{q['id']}/identify", json=dict(rect=[w * .2, h * .12, w * .82, h * .9]))))
                print("   判定", [(x["type"], round(x["score"], 2)) for x in r["types"][:3]])
                r = job(ok(c.post(f"{u}/photo/{q['id']}/autopose")))
                print("   一致率", r["rate"])
            if kind == "recip":
                sh = sheet.part_sheet(t, base, {}, dict(name="1段シリンダ（旧図面）", no="RC-0901-12", project="旧図面の例"), marks=False)
                s = ok(c.post(f"{u}/drawing/{iid}", files=dict(file=("旧図面_1段シリンダ.pdf", export.pdf(sh), "application/pdf"))))
                m = s["drawings"][iid]["matches"]
                ok(c.post(f"{u}/drawing/{iid}/confirm", json=dict(values={k: x["value"] for k, x in m.items() if x["conf"] > .3})))
                P, N, _ = sample_surface(fine_mesh(t, truth), 45000, 3)
                rng = np.random.default_rng(1)
                Rm = cv2.Rodrigues(np.array([.5, -.8, 1.4]))[0]
                Q = (P + rng.normal(0, .12, P.shape)) @ Rm.T + [800, -200, 500]
                Q = Q[Q[:, 2] > np.quantile(Q[:, 2], .1)]
                txt = "\n".join("%.3f %.3f %.3f" % tuple(q) for q in Q).encode()
                ok(c.post(f"{u}/cloud/{iid}", data=dict(scale=1), files=dict(file=("合成点群_1段シリンダ.xyz", txt, "text/plain"))))
                job(ok(c.post(f"{u}/cloudfit/{iid}", json=dict(keys=["B", "H", "t", "ft", "fo", "pcd", "hn"]))))
            r = job(ok(c.post(f"{u}/fit/{iid}", json=dict(ref=ref, ref_value=truth[ref], keys=keys + ints))))
            for k, d in r["dims"].items():
                print(f"   {k} 元 {base[k]:.1f} 真値 {truth[k]:.2f} 写真 {d['value']:.2f} ±{2 * d['sigma']:.2f}")
            print("   ", {k: (truth[k], d["value"], d["sure"]) for k, d in r["ints"].items()}, r["rate"])
            for x in ok(c.get(f"{u}/compare/{iid}")):
                print("   ", x["label"], x["drawing"], x["photo"], x["by"], x["text"])
            s = ok(c.post(f"{u}/infer/{iid}", json=dict()))
            print("   反映後", {k: s["V"][iid][k] for k in keys + ints})
        ok(c.post(u + "/perf"))
        fem = dict(recip=[("cyl1", 0), ("crank", 0)], turbo=[("imp1", 0)], screw=[("casing", 0), ("male", 0), ("sep", 0)])[kind]
        J = [ok(c.post(f"{u}/fem/{i}", json=dict(case=k, quality="normal"))) for i, k in fem]
        if kind != "recip":
            J.append(ok(c.post(u + "/rotor", json={})))
        J.append(ok(c.post(u + "/opt/perf", json=dict(objective="sp"))))
        J.append(ok(c.post(u + "/interference")))
        for j in J:
            r = job(j)
            if "vmax" in r:
                print("   ", r["case"], round(r["p99"]), "/", round(r["allow"]), "最大", round(r["vmax"]), r["state"], r["warn"])
        ok(c.post(u + "/rev", json=dict(note="初版", by="")))
        for f in ("xlsx", "docx", "pdf"):
            r = job(ok(c.post(u + "/report", json=dict(fmt=f))))
            (Path("/tmp") / f"rep_{kind}.{f}").write_bytes(c.get(f"{u}/file/{r['file']}").content)
            store.pdir(pid).joinpath("files", r["file"]).unlink()
        o = Path(__file__).resolve().parent.parent / "samples" / f"{kind}.crwb.zip"
        o.write_bytes(store.export_zip(pid))
        print("作成", o, round(o.stat().st_size / 1e6, 1), "MB")
