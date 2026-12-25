"""補機の追加の型: 箱形電動機、油ポンプ。寸法は一般的な比率から決めた仮定値で、特定の製品の寸法ではない"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import PIPE, flange
from ..draw.view import View, lin, note, three_views
from .static import Motor, _Aux

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
COOL = ("空気冷却器付き", "水冷却器付き", "開放形（吸気フード付き）")
CDN = (25, 32, 40, 50, 65, 80, 100)


def _join(w, L):
    for q in L:
        w = w.union(q)
    return w


@register
class BoxMotor(_Aux):
    """軸端の段付き部が原点、X が軸方向（主電動機と同じ座標）"""
    type, name, color = "boxmotor", "箱形電動機", "#4b7f6b"
    params = (P("hc", "軸心高さ", 500.0, 160, 1400), P("W", "フレーム幅", 1050.0, 300, 3500), P("L", "フレーム長さ", 1500.0, 400, 5000), P("hf", "フレーム高さ(底面から)", 1000.0, 300, 3000), P("ht", "上部冷却器の高さ", 550.0, 100, 1800), P("ds", "軸端径", 110.0, 20, 400), P("ls", "軸端長さ", 210.0, 30, 700),
              P("kW", "定格出力", 1000.0, 30, 30000, "kW"), P("cool", "冷却方式", COOL[0], kind="choice", choices=COOL, group="冷却"), P("dn", "冷却水口 呼び径", 50, 25, 100, "A", "冷却", kind="choice", choices=CDN, tip="水冷却器付きの時だけ使う"))
    note_lines = ("外形は概略。メーカー外形図で確認のこと", "端子箱の向きは配線側に合わせる", "基礎ボルト穴は概略位置を示す")
    nocalc = "外形と質量だけを表す簡略形状です。電動機の強度・温度上昇・回転体の振動は製造者の計算によるため、計算していません。"
    nozzle_na = "電動機の冷却器の口の許容荷重は製造者が決めるため、一般の目安では判定できません"

    @staticmethod
    def tbox(v):
        """端子箱の電線口（部品座標）"""
        return np.array([-v["L"] * .5, v["W"] / 2 + v["W"] * .16, v["hf"] * .25 - v["hc"]])

    @classmethod
    def port(cls, v, k):
        """冷却水口（水冷却器付きの時）。端子箱と反対の側に出す"""
        s = -1 if k == "T1" else 1
        return (-v["L"] * .53 + s * v["L"] * .22, -v["W"] * .45 - 110.0, v["hf"] - v["hc"] + v["ht"] * .5), (0, -1.0, 0)

    @classmethod
    def check(cls, v):
        r = v["hf"] - v["hc"]
        if r < .5 * v["hc"] or r > 1.6 * v["hc"]:
            raise ValueError(f"フレーム高さは、軸心高さの 1.5〜2.6 倍（{1.5 * v['hc']:.0f}〜{2.6 * v['hc']:.0f} mm）で入力してください")
        if v["ds"] > .3 * min(v["W"], v["hc"] * 2):
            raise ValueError("軸端径がフレームに対して太すぎます")
        if v["cool"] == COOL[1] and flange(v["dn"])[0] > min(.8 * v["ht"], .4 * v["L"]):
            raise ValueError("冷却水口が上部冷却器に対して大きすぎます")

    @classmethod
    def build(cls, v):
        L, W, hc, hf, ht = v["L"], v["W"], v["hc"], v["hf"], v["ht"]
        x0, Lf, z0 = -L * .53, L * .9, -hc                                # フレームは x = -0.98L 〜 -0.08L
        f = min(W, hf) * .03
        w = box(Lf, W, hf - 30, x=x0, z=z0 + 30).edges("|X").fillet(f)
        S = []
        for s in (-1, 1):                                                 # 据付の脚とボルト穴
            q = box(Lf, W * .14, 32, x=x0, y=s * W * .5, z=z0)
            for k in (-.4, 0, .4):
                q = q.cut(cyl(max(9, W * .014), 40, z0 - 2, x=x0 + Lf * k, y=s * 5 * round(W * .107)))
            S.append(q)
            for k in (-.3, -.1, .1, .3):                                  # 側面の補強リブ
                S.append(box(14, 26, hf * .8, x=x0 + Lf * k, y=s * (W / 2 + 10), z=z0 + 30))
            S.append(cyl_dir(max(14, W * .02), 40, (x0 + s * Lf * .42, -W / 2 - 38, z0 + hf * .88), Y).union(cyl_dir(max(20, W * .03), 10, (x0 + s * Lf * .42, -W / 2 - 40, z0 + hf * .88), Y)))      # 吊り軸
            S.append(cyl_dir(max(14, W * .02), 40, (x0 + s * Lf * .42, W / 2 - 2, z0 + hf * .88), Y).union(cyl_dir(max(20, W * .03), 10, (x0 + s * Lf * .42, W / 2 + 30, z0 + hf * .88), Y)))
        rb = min(W, 2 * hc, 2 * (hf - hc)) / 2
        for xa, d in ((x0 + Lf / 2, 1), (x0 - Lf / 2, -1)):               # 軸受台（両端）
            for r, h in ((.82, .02), (.44, .045), (.3, L * .08 / L)):
                S.append(cyl_dir(rb * r, L * h + 2, (xa - 2 if d > 0 else xa + 2, 0, 0), (d, 0, 0)))
            for k in range(12):
                a = math.pi * (k + .5) / 6
                S.append(cyl_dir(max(6, rb * .02), L * .02 + 14, (xa - 1 if d > 0 else xa + 1, rb * .76 * math.cos(a), rb * .76 * math.sin(a)), (d, 0, 0)))
        zt = z0 + hf - 2                                                  # 上部の冷却器
        Wt, Lt = W * .9, L * .82
        if v["cool"] == COOL[2]:
            S.append(box(Lt * .6, Wt, ht, x=x0, z=zt).edges("|X and >Z").chamfer(min(ht, Wt) * .3))
        else:
            S += [box(Lt, Wt, ht, x=x0, z=zt), box(Lt + 30, Wt + 30, 20, x=x0, z=zt + ht - 18)]
            if v["cool"] == COOL[0]:                                      # 外扇と吸込口
                S.append(cyl_dir(min(ht, Wt) * .42, L * .1, (x0 - Lt / 2 - L * .1 + 1, 0, zt + ht / 2), X))
            else:
                S.append(box(Lt * .8, 30, ht * .75, x=x0, y=-Wt / 2 - 13, z=zt + ht * .125))
        tb = cls.tbox(v)                                                  # 端子箱
        S += [box(L * .24, W * .24, hf * .32, x=tb[0], y=W / 2 + W * .119, z=tb[2]).edges("|Y").fillet(8), box(L * .25, W * .02, hf * .34, x=tb[0], y=W / 2 + W * .245, z=tb[2] - hf * .01), cyl(W * .045, 32, tb[2] - 30, x=tb[0], y=tb[1])]
        w = _join(w, S)
        for y in (-1, 1):                                                 # 点検ふた（浅い段）
            w = w.cut(box(Lf * .16, 8, hf * .3, x=x0 + Lf * .2, y=y * W / 2, z=z0 + hf * .35).cut(box(Lf * .15, 10, hf * .28, x=x0 + Lf * .2, y=y * W / 2, z=z0 + hf * .36)))
        if v["cool"] != COOL[1]:                                          # 通風口
            Lg = Lt * (.5 if v["cool"] == COOL[2] else .8)
            for k in range(7):
                for y in (-1, 1):
                    w = w.cut(box(Lg, 16, ht * .035, x=x0, y=y * Wt / 2, z=zt + ht * (.12 + .075 * k)))
        if v["cool"] == COOL[1]:
            for k in ("T1", "T2"):
                (x, y, z), d = cls.port(v, k)
                b, h = nozzle((x, y + 110 - 28, z), d, 110.0 - 28, v["dn"], "10K")
                w = w.union(b).cut(h)
        sh = cyl_dir(v["ds"] / 2, v["ls"] + 3, (-3, 0, 0), X).cut(box(v["ls"] * .8, v["ds"] * .25, v["ds"], x=v["ls"] * .58, z=v["ds"] * .38))
        return w.union(cyl_dir(v["ds"] * .62, L * .08 + 1, (-L * .08 - 1, 0, 0), X)).union(sh)

    @classmethod
    def mass_factor(cls, v):
        """中実の外形に対する質量の割合。箱形の実機は、外形の体積あたり 2〜3 t/m³ 程度（フレーム部）という代表値から 0.30 と置いた"""
        return .30

    @classmethod
    def views(cls, v):
        L, h, W, r = v["L"], v["hc"], v["W"], v["hf"] - v["hc"]
        x0, Lf, y = -L * .53, L * .9, 5 * round(W * .107)
        T = [] if v["cool"] != COOL[1] else [note((cls.port(v, "T1")[0][0], cls.port(v, "T1")[0][1]), f"冷却水口 {v['dn']}A", at=(x0 - L * .2, -W * .75), key="dn")]
        return three_views(build_shape(cls.type, v).BoundingBox(), front=[lin((0, 0), (v["ls"], 0), "ls", side="bottom", ref=-h), lin((x0 - Lf * .4, -h), (x0 + Lf * .4, -h), None, side="bottom"), lin((v["ls"], -h), (v["ls"], 0), "hc", side="right"), lin((v["ls"], -h), (v["ls"], r), "hf", side="right", level=2),
                           ], top=[*T, note((v["ls"] * .8, v["ds"] / 2), f"軸端 φ{v['ds']:g}", at=(v["ls"] * 1.1, W * .4), key="ds")], side=[lin((-y, -h), (y, -h), None, side="bottom")],
                           axis={"front": [((-L * 1.08, 0), (v["ls"] + 25, 0))], "side": [((-W / 2 - 20, 0), (W / 2 + 20, 0)), ((0, -h - 15), (0, r + v["ht"] + 20))], "top": [((-L * 1.08, 0), (v["ls"] + 25, 0))]})


@register
class OilPump(_Aux):
    """歯車ポンプ・継手・電動機を 1 つの台に載せた組。原点は台の底面の中央、X が軸方向"""
    deps = ("static",)
    type, name, color = "oilpump", "油ポンプ（電動機付き）", "#a8794a"
    params = (P("dns", "吸込口 呼び径", 50, 15, 200, "A", "ポンプ", kind="choice", choices=tuple(d for d in PIPE if d <= 200)), P("dnd", "吐出口 呼び径", 40, 15, 200, "A", "ポンプ", kind="choice", choices=tuple(d for d in PIPE if d <= 200)), P("cls", "フランジ圧力クラス", "10K", kind="choice", choices=("10K", "20K"), group="ポンプ"),
              P("hc", "軸心高さ(底面から)", 240.0, 60, 900), P("D", "ポンプ胴の高さ", 170.0, 40, 700, group="ポンプ"), P("Lp", "ポンプ長さ", 220.0, 60, 900, group="ポンプ"), P("face", "吸込口〜吐出口の面間", 300.0, 80, 1200, group="ポンプ"),
              P("Dm", "電動機 外径", 220.0, 60, 900, group="電動機"), P("Lm", "電動機 長さ", 320.0, 80, 1400, group="電動機"), P("kW", "電動機 定格出力", 5.5, .1, 500, "kW", "電動機"),
              P("dp", "昇圧", .4, .05, 5, "MPa", "運転", tip="配置検討で、吐出側の配管の圧力を決めるのに使う"))
    note_lines = ("外形は概略。メーカー外形図で確認のこと", "据付後に軸継手の心出しを行うこと", "吸込配管にストレーナを設けること")
    nocalc = "外形と質量だけを表す簡略形状です。ポンプの強度・吐出量・吸込性能と、口の許容荷重は製造者の資料によるため、計算していません。"
    nozzle_na = "ポンプの口の許容荷重は、軸継手の心ずれの許容から製造者が決めるため、一般の目安では判定できません"

    @classmethod
    def geo(cls, v):
        """長手の位置: ポンプ中心 xp、電動機の軸段 xm、台の長さ Lb・幅 Wb・高さ hb"""
        lc = max(90.0, v["Dm"] * .45)                                     # 継手部
        T = v["Lp"] + lc + v["Lm"] * 1.1
        hb = min(100.0, max(30.0, v["hc"] * .3))
        lc += 20 * math.ceil(T / 20) - T                                  # 台の長さを 20 mm 単位にそろえる
        T = 20 * math.ceil(T / 20)
        return dict(xp=T / 2 - v["Lp"] / 2, xm=T / 2 - v["Lp"] - lc, lc=lc, Lb=T + 80, Wb=max(v["Dm"] * 1.15, v["D"] * 1.2) + 60, hb=hb)

    @classmethod
    def port(cls, v, k):
        g, s = cls.geo(v), 1.0 if k == "suc" else -1.0
        return (g["xp"], s * v["face"] / 2, v["hc"]), (0, s, 0)

    @classmethod
    def check(cls, v):
        g, H = cls.geo(v), v["hc"] - cls.geo(v)["hb"]
        lo = max(v["D"] * .55, v["Dm"] * .5) + 12
        if H < lo:
            raise ValueError(f"軸心高さが低く、ポンプか電動機が台に当たります（{lo + g['hb']:.0f} mm 以上を目安に大きくしてください）")
        fo = max(flange(v[k], v["cls"])[0] for k in ("dns", "dnd"))
        if fo / 2 > H - 2:
            raise ValueError("口のフランジが台に当たります。軸心高さを大きくするか、呼び径を小さくしてください")
        if max(PIPE[v["dns"]][0], PIPE[v["dnd"]][0]) > min(v["D"] * .85, v["Lp"] * .85):
            raise ValueError("口の呼び径がポンプの胴に対して大きすぎます")
        if v["face"] < v["D"] * .8 + 2 * flange(max(v["dns"], v["dnd"]), v["cls"])[4] + 40:
            raise ValueError("吸込口〜吐出口の面間が、ポンプの胴に対して短すぎます")

    @classmethod
    def build(cls, v):
        g, hc, D, Lp = cls.geo(v), v["hc"], v["D"], v["Lp"]
        xp, xm, hb, Lb, Wb, lc = g["xp"], g["xm"], g["hb"], g["Lb"], g["Wb"], g["lc"]
        w = box(Lb, Wb, hb).cut(box(Lb - 16, Wb - 16, hb, z=-8))          # 台（下面が開いた箱）
        xf = Lb / 2 - 50
        for x in (-1, 1):
            for y in (-1, 1):
                w = w.union(box(70, 60, 12, x=x * xf, y=y * (Wb / 2 + 25)).cut(cyl(8, 20, -2, x=x * xf, y=y * (Wb / 2 + 32))))
        S = [box(Lp * .62, D * .8, D, x=xp, z=hc - D / 2).edges("|X").fillet(D * .18)]      # ポンプ胴
        S += [cyl_dir(D * .36, Lp * .2, (xp + Lp * .3, 0, hc), X), cyl_dir(D * .3, Lp * .2, (xp - Lp * .5, 0, hc), X)]
        S += [box(Lp * .5, D * .7, hc - hb - D * .4, x=xp, z=hb - 1)]                      # ポンプ台
        S += [cyl(D * .13, D * .3, hc + D / 2 - 2, x=xp - Lp * .1), cyl(D * .08, D * .16, hc + D * .78, x=xp - Lp * .1)]      # 逃し弁
        for k in range(6):
            a = math.pi * (k + .5) / 3
            S.append(cyl_dir(max(4, D * .03), Lp * .62 + 14, (xp - Lp * .31 - 7, D * .32 * math.cos(a), hc + D * .4 * math.sin(a)), X))
        S.append(cyl_dir(D * .1, lc + Lp * .2, (xm - 2, 0, hc), X))                        # 軸
        r = min(max(v["Dm"] * .26, D * .24), hc - hb - 4)
        S.append(cyl_dir(r, lc * .74, (xm + lc * .13, 0, hc), X).union(box(lc * .74, 2 * r, hc - hb, x=xm + lc * .5, z=hb - 1)))      # 継手カバー
        w = _join(w, S)
        m = dict(hc=hc - hb, D=v["Dm"], L=v["Lm"], ds=D * .18, ls=lc * .3, kW=v["kW"])
        w = w.union(Motor.build(m).translate((xm, 0, hc)))
        for k in ("suc", "dis"):
            _, d = cls.port(v, k)
            b, h = nozzle((xp, d[1] * D * .3, hc), d, v["face"] / 2 - D * .3, v["dns" if k == "suc" else "dnd"], v["cls"])
            w = w.union(b).cut(h)
        return w

    @classmethod
    def mass_factor(cls, v):
        """ポンプ・電動機を中実で描いた分の補正（主電動機の係数 0.62 と同じ考え方の代表値）"""
        return .65

    @classmethod
    def views(cls, v):
        g, hc, f = cls.geo(v), v["hc"], v["face"] / 2
        xp = g["xp"]
        return three_views(build_shape(cls.type, v).BoundingBox(), front=[lin((g["Lb"] / 2, 0), (g["Lb"] / 2, hc), "hc", side="right"), lin((50 - g["Lb"] / 2, 0), (g["Lb"] / 2 - 50, 0), None, side="bottom"), lin((g["Lb"] / 2 - 50, 0), (xp, hc), None, side="bottom", ref=0, level=2)],
                           top=[lin((xp, -f), (xp, f), "face", side="right", ref=g["Lb"] / 2), note((xp, f), f"吸込 {v['dns']}A", at=(xp - g["Lb"] * .3, f + 60), key="dns"), note((xp, -f), f"吐出 {v['dnd']}A", at=(xp - g["Lb"] * .3, -f - 60), key="dnd")],
                           axis={"front": [((-g["Lb"] / 2 - 10, hc), (g["Lb"] / 2 + 10, hc)), ((xp, hc - v["D"] * .6), (xp, hc + v["D"] * .6))], "top": [((-g["Lb"] / 2 - 10, 0), (g["Lb"] / 2 + 10, 0)), ((xp, -f - 10), (xp, f + 10))], "side": [((-f - 10, hc), (f + 10, hc)), ((0, -8), (0, hc + v["D"]))]})
