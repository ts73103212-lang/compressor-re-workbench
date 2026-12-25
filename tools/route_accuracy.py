"""写真からの経路復元の精度を測る（検証報告の 3 の表）。合成写真の上で指す位置に正規分布の誤差を加え、折れ点の最大のずれを真値と比べる。
python tools/route_accuracy.py [screw|recip|turbo] [回数]: 1 機種 40 回で約 3 分（4 コア）。機種ごとに同時に流せる
--lens を付けると、画面いっぱいに写る近さで、ゆがみの無い写真とスマホの広角のゆがみの写真を、ゆがみの補正の有無で比べる"""
import sys
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(R), str(R / "tests")]
import unit_photos as U
from crwb.rev import unitphoto as W

MODE = {"2": "2 枚", "2se": "2 枚＋両端", "1s": "1 枚＋始点", "1se": "1 枚＋両端"}


def trial(rng, vs, true, v0, box, ps, cs, mode, lens="auto"):
    """ps: 対応点の誤差 σ [px]、cs: なぞる点の誤差 σ [px]。lens: ゆがみの補正（auto / off）。戻り: (折れ点ごとのずれ, 計算結果, 写真ごとの向き)"""
    p = dict(routes=[], photos=[dict(id=str(k), name=str(k), iid=W.UNIT, camera="Synthetic", f35=U.F35, w=U.W, h=U.H, f=v["cam"][2], f_known=True, lines=[], lens=lens,
                                     points=[dict(p3=p.tolist(), p2=(a + rng.normal(0, ps, 2)).tolist()) for p, a in zip(v["P"], v["uv"])]) for k, v in enumerate(vs[:int(mode[0])])])
    for q in p["photos"]:
        W.solve_pose(p, q)
    views = [dict(fid=q["id"], pts=(v["path"] + rng.normal(0, cs, (len(true), 2))).tolist(), pose=q["pose"], w=U.W, h=U.H, s=W.spx(q)) for q, v in zip(p["photos"], vs)]
    a, b = (dict(p=true[k].tolist(), fix=True) for k in (0, -1))
    r = W.solve(dict(views=views, start=a if "s" in mode else None, end=b if "e" in mode else None, axes=None, type="line", vals=v0, box=box, target=None))
    return np.linalg.norm(np.array(r["P"]) - true, axis=1), r, [q["pose"] for q in p["photos"]]


def lens_table(u, n, clicks=((1.5, 1.5), (3, 6)), modes=("2", "2se", "1se"), K=((0, 0), U.WIDE)):
    """ゆがみの補正の有無で、経路の最大のずれを比べる。戻り: {(K, 誤差, 方法, 補正): 最大のずれの並び}"""
    out = {}
    for k in K:
        iid, _, true, vs = U.views(u, K=k, near=.62)
        v0, box = U.machine(u)[1][iid], [(true.min(0) - 1500).tolist(), (true.max(0) + 1500).tolist()]
        for ps, cs in clicks:
            for mode in modes:
                for lens in ("off", "auto"):
                    rng, e, st, inside, px = np.random.default_rng(0), [], {}, [], []
                    for _ in range(n):
                        try:
                            d, r, Q = trial(rng, vs, true, v0, box, ps, cs, mode, lens)
                        except ValueError:                               # 解けない時は理由を出して止まる
                            st["計算できず"] = st.get("計算できず", 0) + 1
                            continue
                        e.append(float(d.max()))
                        inside += list(d <= np.array(r["s95"]) + 1e-6)
                        for q in Q:
                            st[q["lens"]["state"]] = st.get(q["lens"]["state"], 0) + 1
                            px += [q["k"][0]] if q["k"] else []
                    out[k, ps, mode, lens] = e
                    print(f"{u} ゆがみ {'あり' if any(k) else 'なし'} 対応点 {ps} px 経路 {cs} px {MODE[mode]} 補正 {lens}: 中央値 {np.median(e):.1f} 95% {np.percentile(e, 95):.1f} 最大 {max(e):.0f} mm、"
                          f"95% 幅に入った割合 {np.mean(inside):.2f}" + (f"、判断 {st}、隅の補正 {100 * np.mean(px):.1f}%" if px else f"、判断 {st}"), flush=True)
    return out


if __name__ == "__main__":
    u, n = ([a for a in sys.argv[1:] if a != "--lens"] + ["screw"])[0], int(([a for a in sys.argv[1:] if a != "--lens"][1:] + [40])[0])
    if "--lens" in sys.argv:
        lens_table(u, n)
        raise SystemExit
    iid, _, true, vs = U.views(u)
    v0 = U.machine(u)[1][iid]
    box, rng = [(true.min(0) - 1500).tolist(), (true.max(0) + 1500).tolist()], np.random.default_rng(0)
    for ps, cs in ((1.5, 1.5), (3, 6), (5, 12)):
        for mode, name in MODE.items():
            e, inside, fail, far, silent = [], [], 0, 0, 0
            for _ in range(n):
                try:
                    d, r, _q = trial(rng, vs, true, v0, box, ps, cs, mode)
                except ValueError:                                       # 解けない時は理由を出して止まる
                    fail += 1
                    continue
                e.append(d.max())
                inside += list(d <= np.array(r["s95"]) + 1e-6)
                far += d.max() > 60
                silent += d.max() > 60 and not r["warn"] and not r["err"]
            print(f"{u} 対応点 {ps} px 経路 {cs} px {name}: 中央値 {np.median(e):.1f} 95% {np.percentile(e, 95):.1f} 最大 {max(e):.0f} mm、"
                  f"95% 幅に入った割合 {np.mean(inside):.2f}、60 mm 超 {far} 回（注意なし {silent}）、計算できず {fail}", flush=True)
