"""図面に出る文字を標準的な英語にする。画面の表示は日本語のままで、紙面へ書く時にだけ使う。
辞書にある語の組合せなら訳し、1 か所でも訳せない語が残る時は元の文字のまま返す（利用者が付けた名前を壊さないため）"""
from __future__ import annotations
import functools, re

JP = re.compile(r"[\u3000-\u9fff\uf900-\uffef]")

_W = """
正面図=FRONT VIEW|平面図=TOP VIEW|右側面図=RIGHT SIDE VIEW|左側面図=LEFT SIDE VIEW|側面図=SIDE VIEW|底面図=BOTTOM VIEW|背面図=REAR VIEW
断面 A-A=SECTION A-A|断面（中心線を通る面）=SECTION ON CENTERLINE|断面=SECTION|歯形（軸直角断面）=TOOTH PROFILE (TRANSVERSE SECTION)
正面図（吸込側）=FRONT VIEW (SUCTION SIDE)|断面 A-A（雄ロータ軸心）=SECTION A-A (MALE ROTOR AXIS)|断面（中心線を通る面）（雄ロータ軸心）=SECTION ON CENTERLINE (MALE ROTOR AXIS)|正面図（入口側）=FRONT VIEW (INLET SIDE)
右側面図（管配列）=RIGHT SIDE VIEW (TUBE LAYOUT)|平面図（下面側から見た骨組）=FRAMING PLAN (SEEN FROM BELOW)
品名=TITLE|図番=DWG NO.|材質=MATERIAL|質量 kg=MASS kg|尺度=SCALE|用紙=SIZE|投影法（第三角法）=THIRD ANGLE PROJECTION|ユニット / 案件=UNIT / PROJECT|版=REV.|作成日=DATE|製図=DRAWN|照査=CHECKED|承認=APPROVED|区分=STATUS
参考図=FOR REFERENCE ONLY|参考図（CRWB 自動作図・要照査）=FOR REFERENCE (AUTO-GENERATED, CHECK REQUIRED)|注記=NOTES|部品表による=SEE PARTS LIST|番号=ITEM|部品名=DESCRIPTION|仕様=SPECIFICATION|数=QTY|配管計装図=- Piping and Instrument Arrangement
実測=Measured|図面=Drawing|点群=Scan|写真=Photo|AI推定=AI estimate|規格推論=Standard|連動=Linked|仮定=Assumed|最適化=Optimized
指示なき寸法公差 JIS B 0405-m、幾何公差 JIS B 0419-K=General tolerances: JIS B 0405-m, geometrical: JIS B 0419-K
指示なき角は糸面取り C0.3〜0.5=Break unspecified edges C0.3-0.5
＊印の寸法は推定値。製作前に現物を確認すること=Dimensions marked * are estimates. Verify on the actual part before manufacture
寸法の出所（±は 95% 区間）=DIMENSION SOURCES (± = 95% INTERVAL)
ガスケット・ボルトは仕様ごとにまとめ、代表の 1 か所に照合番号を付けた=Gaskets and bolts are grouped by specification; one representative location is ballooned
主要機器の照合番号は全体図による=For main equipment item numbers, see the general arrangement
照合番号のない部品はケーシング内部にある=Items without balloons are inside the casings
配管・弁・計装の照合番号は配管計装図による=For piping, valve and instrument items, see the piping and instrument arrangement
スクリュ圧縮機ユニット=Screw Compressor Package|ターボ圧縮機ユニット=Turbo Compressor Package|レシプロ圧縮機ユニット=Reciprocating Compressor Package

曲げ部のつぶれ・しわのないこと=Bends shall be free from flattening and wrinkles
支持間隔 1 m 以下。導圧管は 1/10 以上のこう配を付ける=Support spacing 1 m max. Slope impulse lines 1/10 or more
気密試験を行うこと=Perform leak test|端末処理・線番は配線図による=Terminations and wire numbers per wiring diagram
支持間隔 0.5 m 以下。高温部・動く部分から離すこと=Support spacing 0.5 m max. Keep clear of hot and moving parts
普通形ブルドン管圧力計 JIS B 7505-1=Bourdon tube pressure gauge, JIS B 7505-1
常用圧力は最大目盛の 1/3〜2/3 で使用=Normal operating pressure: 1/3 to 2/3 of full scale
外形は概略。メーカー図で確認のこと=Outline is approximate. Confirm with vendor drawing|外形は概略。メーカー承認図で確認のこと=Outline is approximate. Confirm with vendor approval drawing|外形は概略。メーカー外形図で確認のこと=Outline is approximate. Confirm with vendor outline drawing
保護管は流速による振動強度を確認すること=Check thermowell for flow-induced vibration|導圧管は計器に荷重を掛けないよう支持すること=Support impulse lines so that no load acts on the instrument
外形寸法だけを示す。内部構造は表していない=Outline dimensions only. Internals are not shown
寸法は管中心・フランジ面の間隔を示す=Dimensions are to pipe centerlines and flange faces
エルボ JIS B 2312、フランジ JIS B 2220=Elbows: JIS B 2312, flanges: JIS B 2220|突合せ溶接部の非破壊試験は適用規格による=NDE of butt welds per applicable code|突合せ溶接部は放射線透過試験=Radiographic examination of butt welds
管は中実で表示。質量は管厚から計算した概略値=Tubes are shown solid. Mass is estimated from wall thickness|管端は拡管＋シール溶接=Tube ends: expanded and seal welded
接続部はボンド線を取り付けること=Fit bonding jumpers at joints|溶融亜鉛めっき仕上げ=Finish: hot-dip galvanized|支持間隔 1.5 m 以下=Support spacing 1.5 m max.
反射式ガラス液面計。ボールチェック弁付き=Reflex glass level gauge with ball check valves|ガラスの保護カバーを取り付けること=Fit protective cover over glass
保護等級 IP55 以上=Enclosure rating IP55 or better|予備端子 20% 以上を設けること=Provide 20% or more spare terminals|接地端子を設けること=Provide earth terminal
流れ方向は本体矢印による=Flow direction per arrow on body|コイルを上向きに取り付けること=Install with coil upward
相手フランジ JIS B 2220=Mating flange: JIS B 2220|寸法は代表値。メーカー標準寸法で手配のこと=Dimensions are typical. Order to vendor standard dimensions|使用温度・圧力・流体の適合を確認すること=Confirm suitability for temperature, pressure and fluid
六角ボルト JIS B 1180、六角ナット JIS B 1181=Hexagon bolts: JIS B 1180, hexagon nuts: JIS B 1181|締付は対角順に 3 回以上に分けて行う=Tighten in diagonal sequence in 3 or more passes|1 組はボルト・ナット全数を示す=One set includes all bolts and nuts
面間寸法 JIS B 2002 の代表値=Face-to-face: typical values of JIS B 2002|吹出し圧力・吹出し量は仕様書による=Set pressure and capacity per specification|出口管は安全な場所へ導くこと=Lead discharge pipe to a safe location
ベローズの板厚・層数はメーカー設計による=Bellows thickness and plies per vendor design|配管のねじれを与えないこと=Do not apply torsion from piping|据付時に輸送用ボルトを外すこと=Remove shipping bolts at installation
エレメント交換スペースを確保すること=Provide clearance for element replacement|Uボルトは締めすぎず、熱伸びを拘束しないこと=Do not overtighten U-bolts. Allow thermal expansion|ベースはすみ肉溶接 脚長 6=Base: fillet weld, leg length 6
スタッドボルト JIS B 1173、六角ナット JIS B 1181=Stud bolts: JIS B 1173, hexagon nuts: JIS B 1181|締付は対角順に 3 回以上に分け、規定トルクで行う=Tighten to specified torque in diagonal sequence in 3 or more passes
フランジ JIS B 2220=Flanges: JIS B 2220|フランジ JIS B 2220 10K=Flanges: JIS B 2220 10K|枝管の付け根は完全溶込み溶接=Branch connection: full penetration weld|溶接後 放射線透過試験（適用規格による）=Radiographic examination after welding (per applicable code)
耐圧試験は設計圧力の 1.5 倍=Pressure test at 1.5 x design pressure|内部のバッフル・オリフィスは脈動解析の結果による=Internal baffles and orifices per pulsation study|内面ホーニング Ra 0.4=Bore honed Ra 0.4
鋳造公差 JIS B 0403 CT10=Casting tolerance: JIS B 0403 CT10|耐圧試験: 設計圧力×1.5（適用規格で確認）=Pressure test: 1.5 x design pressure (confirm with applicable code)|パッキン摺動部 HRC55 以上、Ra 0.2=Packing contact surface: HRC55 min., Ra 0.2
油穴・隅肉は詳細図による（隅肉 R は軸径の5%以上）=Oil holes and fillets per detail drawing (fillet R: 5% of shaft dia. min.)|超音波探傷検査を行う=Ultrasonic examination required|歯面は歯形データに従う=Tooth flanks per profile data
指示なき角部は C1=Unspecified corners: C1|動釣合い等級 G2.5（JIS B 0905）=Dynamic balance grade G2.5 (JIS B 0905)|動釣合い等級 G1.0（JIS B 0905）=Dynamic balance grade G1.0 (JIS B 0905)|ボアの同軸度・平行度は組立図による=Bore coaxiality and parallelism per assembly drawing
溶接後 放射線透過試験を行う=Radiographic examination after welding|耐圧試験: 適用規格による=Pressure test per applicable code|管束は員数・外径のみ指示し、図では省略する=Tube bundle: quantity and OD only, omitted in views
エルボ: ロング(1.5D) JIS B 2312=Elbows: long radius (1.5D) JIS B 2312|溶接は連続すみ肉 脚長 6=Welds: continuous fillet, leg length 6|上面平面度 2 mm 以内=Top surface flatness within 2 mm|塗装は塗装仕様書による=Painting per painting specification
全閉外扇形。端子箱の向きは配線側に合わせる=TEFC. Terminal box orientation to suit wiring side|外形は概略。盤図による=Outline is approximate. See panel drawing|扉の開き勝手・保守空間を確保すること=Provide door swing and maintenance clearance|ケーブルは下面から引き込む=Cable entry from bottom
踏ざん φ22、間隔 300（JIS B 9713-4）=Rungs φ22 at 300 spacing (JIS B 9713-4)|背かご 平鋼 50×6、縦さん 40×6×7 本=Cage: flat bar 50×6, vertical bars 40×6×7 pcs|壁つなぎは建物側のはりへ固定する=Fix wall ties to building beams
昇降高さ 3 m 超は背かごか墜落制止用器具の設備を設けること=Climbs over 3 m: provide cage or fall arrest system|過回転試験: 定格の115%×1分=Overspeed test: 115% of rated speed for 1 min|浸透探傷検査を全面に行う=Liquid penetrant examination on all surfaces
歯車諸元は別表による=Gear data per separate table|軸受部の円筒度 0.005=Journal cylindricity 0.005|渦室断面は 45°ごとの断面表による=Volute sections per table at every 45°
手すり 高さ=Handrail height|接合 高力ボルト M16、柱脚 アンカーボルト。部材・接合部・柱脚は構造計算で決めること=Joints: high-strength bolts M16, bases: anchor bolts. Members, joints and bases to be verified by structural calculation
床高さは床上面、柱間は柱心の寸法=Floor levels to top of floor, bays to column centers|グレーチング I-32×5@30（図は縦材を 100 mm 間隔にまとめ、等価な質量で表示）=grating I-32×5@30 (shown with bars at 100 mm pitch, equivalent mass)
しま鋼板 t6=checkered plate t6|床板なし=no floor plate|手すり 支柱 32A、上段・中段 25A=Handrail: posts 32A, top and mid rails 25A|上端は床ばりへ M16、足元は M16 アンカーで固定=Fix top to floor beam with M16, foot with M16 anchors
上段・中段・つま先板の間は 500 mm 以下（JIS B 9713-3）=Gaps between top rail, mid rail and toe board: 500 mm max. (JIS B 9713-3)|支柱ベースは M12×4 本、または溶接で固定=Post bases: fix with M12×4 bolts or by welding
給排気の開口は発熱量から決めた風量で確認すること=Check vent openings for air flow required by heat load|外形は概略。ガス検知・消火・照明は仕様書による=Outline is approximate. Gas detection, fire fighting and lighting per specification|扉なし=No door

雄ロータ=Male Rotor|雌ロータ=Female Rotor|ロータケーシング=Rotor Casing|軸受カバー=Bearing Cover|吐出側軸受カバー=Discharge End Bearing Cover|吸込側軸受カバー=Suction End Bearing Cover|インペラ=Impeller|ピニオン軸=Pinion Shaft|スクロールケーシング=Scroll Casing|スクロール=Scroll
シリンダ=Cylinder|シリンダカバー=Cylinder Cover|ピストン=Piston|ピストンロッド=Piston Rod|連接棒=Connecting Rod|クランク軸=Crankshaft|クランクケース=Crankcase|クランクケース座=Crankcase Pedestal|圧力容器=Pressure Vessel|多管式熱交換器=Shell and Tube Heat Exchanger|配管スプール=Pipe Spool
共通架台=Common Baseframe|主電動機=Main Motor|増速機ケーシング=Gear Casing|増速機座=Gearbox Pedestal|軸継手=Shaft Coupling|制御盤=Control Panel|機器座=Equipment Pedestal|電動機座=Motor Pedestal|圧縮機座=Compressor Pedestal|クロスヘッド=Crosshead|中間筒=Distance Piece|配管（自由経路）=Piping (Free Route)
ガスケット=Gasket|フランジボルト・ナット=Flange Bolts and Nuts|ボルト・ナット=Bolts and Nuts|弁=Valve|安全弁=Safety Valve|伸縮継手=Expansion Joint|吸込フィルタ・サイレンサ=Suction Filter Silencer|吸込フィルタ=Suction Filter|配管サポート=Pipe Support|追加の配管サポート=Added Pipe Support|吸込配管サポート=Suction Pipe Support|伝熱管束=Tube Bundle
スタッドボルト・ナット=Stud Bolts and Nuts|スタッドボルト=Stud Bolts|水室ボルト=Channel Bolts|枝管付き短管（ティー）=Tee Spool|脈動防止容器=Pulsation Bottle|導圧管・チューブ=Impulse Tubing|導圧管=Impulse Tube|ケーブル=Cable|ケーブルラック=Cable Tray|圧力計=Pressure Gauge|温度計・測温抵抗体=Thermometer / RTD|温度計=Thermometer
圧力・差圧伝送器=Pressure / DP Transmitter|圧力伝送器=Pressure Transmitter|液面計=Level Gauge|中継端子箱=Junction Box|電磁弁=Solenoid Valve|汎用機器（外形）=Generic Equipment (Outline)|鉄骨架構（床・筋かい・手すり・はしご）=Steel Structure (Floors, Braces, Handrails, Ladder)|垂直はしご=Vertical Ladder|鉄骨階段=Steel Stairs|手すり（自由経路）=Handrail (Free Route)|防音カバー=Acoustic Enclosure
油分離器=Oil Separator|油クーラ=Oil Cooler|クーラ=Cooler|中間冷却器=Intercooler|冷却器=Cooler|吸込配管=Suction Piping|吐出配管=Discharge Piping|送出配管=Delivery Piping|吐出逆止弁=Discharge Check Valve|送出弁=Delivery Valve|油止め弁=Oil Stop Valve|油配管=Oil Piping|冷却水 入口管=Cooling Water Inlet Pipe|冷却水 出口管=Cooling Water Outlet Pipe|冷却水入口弁=Cooling Water Inlet Valve|冷却水入口=Cooling Water Inlet|冷却水出口=Cooling Water Outlet
吸込調節弁=Suction Control Valve|入口弁=Inlet Valve|吐出ティー=Discharge Tee|ティー=Tee|計装ケーブル=Instrument Cable|動力ケーブル=Power Cable|吸込口=Suction Nozzle|吐出口=Discharge Nozzle|分離器入口=Separator Inlet|分離器出口=Separator Outlet|分離器 油出口=Separator Oil Outlet|分離器=Separator|ケーシング給油口=Casing Oil Inlet|吸込=Suction|吐出=Discharge|送出=Delivery|給油=Oil Supply|ガス入口=Gas Inlet|ガス出口=Gas Outlet|入口側=Inlet Side|出口側=Outlet Side|入口=Inlet|出口=Outlet|容器=Bottle|逆止弁=Check Valve

ロング 1.5D=Long 1.5D|ショート 1.0D=Short 1.0D|曲げ 3D=Bend 3D|溶接=Welded|うず巻形=Spiral wound|リング形=Ring type|全面形=Full face|仕切弁=Gate valve|玉形弁=Globe valve|ボール弁=Ball valve|バタフライ弁=Butterfly valve|手動=Manual|空気作動=Pneumatic|両側=Both ends|片側=One end|くい込み継手=Compression fitting
計装 CVVS 2sq-2C=Instrument CVVS 2sq-2C|計装 CVVS 2sq-10C=Instrument CVVS 2sq-10C|熱電対 補償導線=TC compensating cable|電力 CV 3C=Power CV 3C|電線管 G22=Conduit G22|ゲージ弁=Gauge valve|サイホン管=Siphon|測温抵抗体 Pt100=RTD Pt100|熱電対 K=Thermocouple K|バイメタル式=Bimetal|フランジ 25A 20K=Flange 25A 20K|圧力スイッチ=Pressure switch|差圧=Differential pressure|圧力=Pressure|スタンション 50A=Stanchion 50A|壁・架台取付=Wall / frame mount|箱形=Box|縦円筒=Vertical cylinder|横円筒=Horizontal cylinder
SCM440(調質)=SCM440 (Q&T)|SCM435(ボルト)=SCM435 (bolt)|黄銅 C3604=Brass C3604|膨張黒鉛=Expanded graphite|うず巻形(SUS304/黒鉛)=SUS304/graphite
なし=None|あり=Yes|脚=Legs|スカート=Skirt|サドル=Saddle|グレーチング=Grating|しま鋼板=Checkered plate|X形=X type|K形=K type|片流れ=Single diagonal|方づえ=Knee brace|後面だけ=Rear only|前後両面=Front and rear|全部の床=All floors|最上段だけ=Top floor only|背かごなし=No cage|背かご付き=With cage|前(-Y)=Front(-Y)|右(+X)=Right(+X)|後(+Y)=Rear(+Y)|左(-X)=Left(-X)|右だけ=Right only|左だけ=Left only|左右=Both|左=Left|右=Right|予備=Spare

雄ロータ外径=Male rotor OD|軸間距離=Center distance|歯部長さ=Lobe length|雄歯数=Male lobes|雌歯数=Female lobes|雄ねじれ角=Male wrap angle|軸受部径=Journal dia.|軸受部長さ=Journal length|駆動軸端径=Drive end dia.|駆動軸端長さ=Drive end length|雄側ボア径=Male bore dia.|雌側ボア径=Female bore dia.|ボア長さ=Bore length|胴板厚=Shell thickness|端面フランジ幅=End flange width|端面フランジ厚=End flange thk.|締付ボルト本数=No. of bolts|ボルト穴径=Bolt hole dia.
外形の作り込み=Exterior detail|段数=Stages|大歯車軸〜小歯車軸の距離=Bull gear to pinion center distance|増速機ケーシングの厚さ(軸方向)=Gear casing thickness (axial)|渦室中央〜吸込口の面=Volute center to suction face|段の軸心〜吐出口の面=Stage axis to discharge face|軸心〜吐出口の面=Shaft axis to discharge face|吐出口の向き=Discharge direction|上向き=Up|横向き=Horizontal|下向き=Down|羽根車の外径=Impeller OD
軸受箱の長さ=Bearing housing length|軸受箱の外径=Bearing housing OD|シリンダ列数=Cylinder rows|シリンダの間隔=Cylinder spacing|クランクケースの幅=Crankcase width|クランクケースの高さ=Crankcase height|案内筒の外径=Crosshead guide OD|案内筒の長さ=Crosshead guide length|シリンダの高さ=Cylinder height|シリンダ中心〜口の面=Cylinder center to nozzle face|口の圧力クラス=Nozzle rating|はずみ車の外径=Flywheel OD|はずみ車の幅=Flywheel width|シリンダ内径=Cylinder bore
増速機一体型 多段ターボ圧縮機=Integrally Geared Turbo Compressor|片持ち 1 軸ターボ圧縮機=Overhung Turbo Compressor|竪型レシプロ圧縮機=Vertical Reciprocating Compressor
吸込口 呼び径=Suction nozzle DN|吐出口 呼び径=Discharge nozzle DN|吸込口 高さ(軸心から)=Suction height (axis)|吐出口 高さ(軸心から)=Discharge height (axis)|吐出端壁厚=Discharge wall thk.|端壁 軸穴径=End wall bore dia.|雄側軸受穴径=Male brg. bore dia.|雌側軸受穴径=Female brg. bore dia.|全長=Overall length|板厚=Plate thickness|雄側フランジ外半径=Male flange radius|雌側フランジ外半径=Female flange radius|フランジ厚=Flange thickness|軸貫通穴径=Shaft hole dia.|端板厚=End plate thk.
外径=Outside dia.|出口幅=Outlet width|入口シュラウド径=Inlet shroud dia.|入口ハブ径=Inlet hub dia.|軸方向長さ(羽根)=Axial length (blade)|羽根枚数=No. of blades|出口後退角=Backsweep angle|入口羽根角=Inlet blade angle|羽根厚=Blade thickness|主板外周厚=Hub disk rim thk.|軸穴径=Bore dia.|背面ボス長さ=Rear boss length|側板(シュラウドカバー)=Shroud cover|側板厚=Shroud thickness|歯車部外径=Gear OD|歯車部長さ=Gear length|シール部長さ=Seal length|シール部径=Seal dia.
インペラ取付部径=Impeller fit dia.|インペラ取付部長さ=Impeller fit length|インペラ取付端数=Impeller ends|インペラ外径=Impeller OD|ディフューザ出口径=Diffuser outlet dia.|ディフューザ幅=Diffuser width|渦室出口内径=Volute outlet ID|渦室板厚=Volute wall thk.|吸込内径=Suction ID|吸込フランジ 呼び径=Suction flange DN|吸込短管長さ=Suction stub length|シュラウド軸方向長さ=Shroud axial length|側壁厚=Side wall thk.|吐出フランジ 呼び径=Discharge flange DN|吐出管端までの長さ=To discharge face|背面開口径=Rear opening dia.|背面ボルト本数=No. of rear bolts
シリンダ内径=Cylinder bore|胴長さ=Barrel length|端面フランジ外径=End flange OD|ボルト穴中心円径=Bolt circle dia.|ボルト本数=No. of bolts|ノズル高さ(軸心から)=Nozzle height (axis)|水ジャケットすきま=Water jacket gap|はめあい径=Fit dia.|インロー高さ=Spigot height|リブ高さ=Rib height|幅=Width|ロッド穴径=Rod hole dia.|ピストンリング本数=No. of piston rings|リング溝幅=Ring groove width|リング溝深さ=Ring groove depth|軽量化空洞=Lightening cavity
ロッド径=Rod dia.|胴部長さ=Body length|ピストン側はめあい径=Piston end fit dia.|ピストン側長さ=Piston end length|クロスヘッド側ねじ外径=Crosshead thread dia.|クロスヘッド側長さ=Crosshead end length|中心間距離=Center distance|大端穴径=Big end bore|大端外径=Big end OD|小端穴径=Small end bore|小端外径=Small end OD|桿部高さ(小端側)=Shank height (small)|桿部厚=Shank thickness|ストローク=Stroke|クランクピン数=No. of crankpins|主軸径=Main journal dia.|クランクピン径=Crankpin dia.|主軸受部長さ=Main journal length|クランクピン長さ=Crankpin length|ウェブ厚=Web thickness|ウェブ幅=Web width
幅(シリンダ軸方向)=Width (cylinder axis)|長さ(クランク軸方向)=Length (crank axis)|高さ=Height|クランク軸心高さ=Crank axis height|壁厚=Wall thickness|主軸受ハウジング穴径=Main brg. housing bore|クロスヘッド案内穴径=Crosshead guide bore|シリンダ数=No. of cylinders|第1シリンダ位置=1st cylinder position|シリンダ間隔=Cylinder pitch|胴内径=Shell ID|胴長さ(TL-TL)=Shell length (TL-TL)|鏡板厚=Head thickness|支持方式=Support type|支持高さ(TLから)=Support height (TL)
N1 入口 呼び径=N1 inlet DN|N1 高さ=N1 height|N1 方位=N1 azimuth|N2 上部出口 呼び径=N2 top outlet DN|N3 側面 呼び径=N3 side DN|N3 高さ=N3 height|N3 方位=N3 azimuth|ノズル突出し=Nozzle projection|フランジ圧力クラス=Flange class|N4 安全弁座 呼び径=N4 PSV seat DN|液面計座=Level gauge nozzles|液面計座 下側高さ=LG lower height|液面計座 中心間=LG center distance|液面計座 方位=LG azimuth|点検口 呼び径=Inspection hole DN|点検口 高さ=Inspection hole height|点検口 方位=Inspection hole azimuth
伝熱管長さ=Tube length|水室長さ=Channel length|管板厚=Tubesheet thk.|伝熱管外径=Tube OD|伝熱管本数=No. of tubes|フィン面積比=Fin area ratio|胴側ノズル 呼び径=Shell nozzle DN|管側ノズル 呼び径=Tube side nozzle DN|サドル高さ(軸心から)=Saddle height (axis)|呼び径=Nominal dia. DN|スケジュール=Schedule|経路(軸の順)=Route (axis order)|区間1=Leg 1|区間2=Leg 2|区間3=Leg 3|区間4=Leg 4|端フランジ=End flange|全幅=Overall width|主桁 H形鋼=Main beam H-section|横桁本数=No. of cross beams|上板厚=Top plate thk.|吊り金具=Lifting lugs
軸心高さ=Shaft height|フレーム外径=Frame OD|フレーム長さ=Frame length|軸端径=Shaft end dia.|軸端長さ=Shaft end length|定格出力=Rated output|軸方向長さ=Axial length|低速軸心高さ=LS shaft height|ピニオン軸 貫通径=Pinion bore dia.|低速軸径=LS shaft dia.|長さ=Length|奥行=Depth|クランク側長さ=Crank end length|ロッド側長さ=Rod end length|連接棒溝幅=Con-rod slot width|ピン径=Pin dia.|ロッドねじ径=Rod thread dia.|内径=Inside dia.|クランク側フランジ径=Crank end flange dia.|シリンダ側フランジ径=Cyl. end flange dia.|シリンダ側 ボルト穴中心円径=Cyl. end bolt circle|シリンダ側 ボルト本数=Cyl. end no. of bolts|シリンダ側 ボルト穴径=Cyl. end bolt hole
経路点=Route points|エルボ=Elbow|始端=Start end|終端=Other end|形式=Type|厚さ=Thickness|相手側クラス=Mating flange class|はさみ厚さ（ガスケット等）=Grip insert thk.|面間寸法=Face-to-face|操作=Operation|入口呼び径=Inlet DN|出口呼び径=Outlet DN|入口クラス=Inlet class|入口面〜出口中心=Inlet face to outlet CL|軸心〜出口面=Axis to outlet face|全高=Overall height|レバー=Lever|山数=No. of convolutions|胴径=Body dia.|フランジ〜胴=Flange to body|管中心高さ=Pipe center height|ベース幅=Base width
伝熱管長さ(管板内面間)=Tube length (inside)|伝熱管厚さ=Tube wall thk.|管ピッチ比=Tube pitch ratio|邪魔板枚数=No. of baffles|邪魔板 切欠き率=Baffle cut|邪魔板 板厚=Baffle thickness|ボルト中心円径=Bolt circle dia.|本数=Quantity|ねじの呼び=Thread size|締結厚さ=Grip length|ナット=Nuts|位相=Phase angle|枝管 呼び径=Branch DN|主管 フランジ=Run flange|枝管 フランジ=Branch flange|軸心〜枝管フランジ面=Axis to branch face|下側ノズル 呼び径=Lower nozzle DN|上側ノズル 呼び径=Upper nozzle DN|上側ノズルのずれ=Upper nozzle offset
肉厚=Wall thickness|曲げ半径=Bend radius|端部継手=End fittings|種類=Type|仕上り外径=Finished OD|許容曲げ半径 / 外径=Min. bend radius / OD|条数=No. of runs|親桁高さ=Side rail height|子桁間隔=Rung spacing|支持脚高さ=Support leg height|目盛板 外径=Dial OD|サイホン・ダンパ=Siphon / snubber|接続ねじ=Connection thread|目盛上限=Full scale|取付ボス 長さ=Boss length|挿入長さ=Insertion length|取付部〜端子箱=Fitting to head|保護管外径=Thermowell OD|取付=Mounting|計器中心高さ=Instrument height|マニホールド弁=Manifold valve|取付中心間=Mounting centers
接続 呼び径=Connection DN|フランジ面〜計器中心=Flange face to gauge CL|ケーブルグランド数=No. of cable glands|グランド外径=Gland OD|脚の高さ=Leg height|本体長さ=Body length|本体幅=Body width|本体高さ=Body height|コイル高さ=Coil height|コイル幅=Coil width|形=Shape|長さ / 直径(縦円筒)=Length / dia. (vert.)|幅 / 直径(横円筒)=Width / dia. (horiz.)|質量=Mass
長手 柱心間=Long. column centers|幅 柱心間=Trans. column centers|長手の柱間数=Long. bays|幅の柱間数=Trans. bays|床の段数=No. of floors|1 段目の床高さ=1st floor level|2 段目以上の階高=Upper storey height|柱 H形鋼=Column H-section|大ばり H形鋼=Girder H-section|小ばり H形鋼=Beam H-section|小ばり間隔（上限）=Max. beam spacing|床=Floor|柱脚ベース板厚=Base plate thk.|長手の筋かい=Long. bracing|長手の筋かい 面=Long. brace faces|幅方向の筋かい=Trans. bracing|筋かい 山形鋼=Brace angle section
手すり 前(-Y)=Handrail front (-Y)|手すり 右(+X)=Handrail right (+X)|手すり 後(+Y)=Handrail rear (+Y)|手すり 左(-X)=Handrail left (-X)|手すりを付ける床=Handrail floors|手すり高さ=Handrail height|はしご=Ladder|はしごの面=Ladder face|はしごの位置（面の中央から）=Ladder offset|降り口の床高さ=Landing level|踏ざんの幅=Rung width|踏ざん〜床の縁=Rung to floor edge|手掛かり高さ（床から）=Grab rail height|背かご=Cage|背かごの下端=Cage bottom level|壁つなぎの段数=No. of wall ties
昇り高さ=Rise|傾き=Slope|踏板の幅=Tread width|蹴上げ（目標）=Riser (target)|側板のせい=Stringer depth|手すり=Handrail|手すり高さ（段鼻から）=Handrail height (nosing)|支柱間隔（上限）=Max. post spacing|手すり管 呼び径=Handrail pipe DN|つま先板の高さ=Toe board height|つま先板の側=Toe board side|高さ（屋根上面）=Height (roof top)|パネル厚=Panel thickness|土台みぞ形鋼の高さ=Base channel height|パネル幅（上限）=Max. panel width|正面の扉=Front doors|扉の幅=Door width|扉ののぞき窓=Door window|給気ルーバ=Inlet louver|屋根の排気フード=Roof exhaust hood|配管貫通口 径=Pipe penetration dia.
N2 出口 呼び径=N2 outlet DN|サドル幅=Saddle width|コア側板厚=Side plate thickness|横置き容器=Horizontal Vessel|U字管式熱交換器=U-tube Heat Exchanger|プレートフィン熱交換器=Plate-fin Heat Exchanger|箱形電動機=Box-frame Motor|油ポンプ（電動機付き）=Oil Pump with Motor|油ポンプ=Oil Pump
軸心高さ(底面から)=Centerline height (from base)|サドル間隔=Saddle spacing|N1 位置(左 TL から)=N1 location (from left TL)|N2 位置(左 TL から)=N2 location (from left TL)|N3 位置(左 TL から)=N3 location (from left TL)|N4 位置(左 TL から)=N4 location (from left TL)
N3 底部 呼び径=N3 bottom nozzle size|液面計座 位置(左 TL から)=Level gauge connection location (from left TL)|サドルの片側は長穴とし、熱伸びを拘束しないこと=Slot the holes of one saddle to allow thermal expansion
伝熱管 直管長さ=Tube straight length|伝熱管肉厚=Tube wall thickness|U 字管本数=Number of U-tubes|バッフル間隔=Baffle spacing|伝熱管は中心断面の列だけを図示し、質量は全数で計算=Only tubes in the center plane are shown. Mass includes all tubes
管束を引き抜く空間を水室側に確保すること=Provide tube bundle removal space at channel end|コア長さ=Core length|コア幅=Core width|層数(両流体の合計)=Number of layers (both fluids)|フィン高さ=Fin height|フィンピッチ=Fin pitch|フィン板厚=Fin thickness
仕切板厚=Parting sheet thickness|ヘッダ板厚=Header thickness|冷却側ヘッダ直径=Coolant header diameter|ガス側ノズル 呼び径=Gas nozzle size|冷却側ノズル 呼び径=Coolant nozzle size|コア中心高さ(底面から)=Core center height (from base)
アルミニウム合金製、真空ろう付け=Aluminum alloy, vacuum brazed|コアは中実で図示し、質量はフィン・仕切板から計算=Core is shown solid. Mass is calculated from fins and parting sheets
フランジ JIS B 2220 10K（ルーズフランジとし、異種金属の絶縁を行う）=Flanges: JIS B 2220 10K, loose type with dissimilar metal insulation|ノズルに配管荷重を掛けないこと=Do not apply piping loads to nozzles
フレーム幅=Frame width|フレーム高さ(底面から)=Frame height (from base)|上部冷却器の高さ=Top cooler height|冷却方式=Cooling method|冷却水口 呼び径=Cooling water connection size|空気冷却器付き=With air-to-air cooler|水冷却器付き=With air-to-water cooler|開放形（吸気フード付き）=Open type with intake hood
端子箱の向きは配線側に合わせる=Terminal box orientation to suit wiring side|基礎ボルト穴は概略位置を示す=Foundation bolt holes are approximate
ポンプ胴の高さ=Pump body height|ポンプ長さ=Pump length|吸込口〜吐出口の面間=Face-to-face, suction to discharge|電動機 外径=Motor diameter|電動機 長さ=Motor length|電動機 定格出力=Motor rated power|昇圧=Differential pressure
冷却水 入口温度=Cooling water inlet temp.|冷却水量=Cooling water flow|ガス側フィン形式=Gas side fin type|セレート長さ=Serration length|プレーン=Plain|セレート=Serrated
据付後に軸継手の心出しを行うこと=Align coupling after installation|吸込配管にストレーナを設けること=Provide strainer in suction piping

片持ち 1 軸ターボ圧縮機ユニット=Overhung Turbo Compressor Package|後部冷却器=Aftercooler|高速軸継手=High-speed Coupling|電動機=Motor|増速機=Gearbox|圧縮機=Compressor|冷却器出口配管=Cooler Outlet Piping|冷却器出口=Cooler Outlet
竪型レシプロ圧縮機ユニット=Vertical Reciprocating Compressor Package|送出配管サポート=Delivery Pipe Support|行程 / シリンダの高さ=Stroke / cylinder height|ピストンロッド径 / 案内筒の外径=Piston rod dia. / crosshead guide OD|連接棒の長さ / 行程=Connecting rod length / stroke
出口幅 / 外径=Outlet width / OD|入口シュラウド径 / 外径=Inlet shroud dia. / OD
"""
WORDS = dict(q.split("=", 1) for l in _W.strip().splitlines() for q in l.split("|") if q)

ORD = {"1": "1st", "2": "2nd", "3": "3rd"}
_st = lambda n: f"{ORD.get(n, n + 'th')} Stage"
N = r"([\d.,+\-]+)"
# 数値の入る文。{0} は訳した部分文字列
RULES = [(re.compile(a + r"\Z"), b) for a, b in (
    (rf"切断長さ {N} mm、曲げ {N} か所 R{N}", "Cut length {0} mm, {1} bends R{2}"),
    (rf"(.+)、経路長 {N} m × {N} 本（余長を別に見込む）", "{0}, route length {1} m × {2} (add allowance)"),
    (rf"最小曲げ半径 {N} mm が許容 {N} mm を下回る。経路の見直しが必要", "Min. bend radius {0} mm is below allowable {1} mm. Revise route"),
    (rf"目盛範囲 0〜{N} MPa、接続 (.+)、A 形", "Range 0-{0} MPa, connection {1}, type A"),
    (rf"φ{N} 0〜{N} MPa", "φ{0} 0-{1} MPa"),
    (rf"0〜{N} MPa", "0-{0} MPa"),
    (rf"(.+)、保護管 φ{N} 挿入 {N} mm、取付 (.+)", "{0}, thermowell φ{1}, insertion {2} mm, mounting {3}"),
    (rf"(.+)伝送器、導圧口 {N} 口、電線口 (.+)", "{0} transmitter, {1} process port(s), conduit entry {2}"),
    (r"(.+) 導圧口", "{0} process port"),
    (rf"質量 {N} kg（入力値）", "Mass {0} kg (input value)"),
    (rf"展開長 {N} mm、曲がり {N} か所（(.+)）", "Developed length {0} mm, elbows: {1} ({2})"),
    (rf"六角ボルト M{N}×{N} … {N} 本、六角ナット M{N} … {N} 個", "Hex bolts M{0}×{1}: {2} pcs, hex nuts M{3}: {4} pcs"),
    (rf"締結厚さ {N} mm", "Grip length {0} mm"),
    (rf"出口 {N}A (.+)", "Outlet {0}A {1}"), (rf"入口 {N}A (.+)", "Inlet {0}A {1}"), (rf"吸込 {N}A (.+)", "Suction {0}A {1}"), (rf"吐出 {N}A (.+)", "Discharge {0}A {1}"), (rf"胴側 {N}A", "Shell side {0}A"),
    (rf"{N} 山", "{0} convolutions"), (rf"{N}A 用 Uボルト", "U-bolt for {0}A"),
    (rf"伝熱管 φ{N}×t{N}×{N} 本、正三角形配列 ピッチ {N}", "Tubes φ{0}×t{1}×{2} pcs, triangular pitch {3}"),
    (rf"伝熱管 φ{N}×{N} 本", "Tubes φ{0}×{1} pcs"),
    (rf"伝熱面積（外面・裸管）{N} m²", "Heat transfer area (outside, bare) {0} m²"),
    (rf"邪魔板 {N} 枚、切欠き {N}%", "Baffles: {0}, cut {1}%"),
    (rf"M{N} スタッドボルト {N} 本、六角ナット {N} 個", "Stud bolts M{0}: {1} pcs, hex nuts: {2} pcs"),
    (rf"M{N}×{N}本", "M{0}×{1} pcs"),
    (rf"溝 {N} 本 深さ {N}", "{0} grooves, depth {1}"), (rf"ピン φ{N} h6", "Pin φ{0} h6"),
    (rf"歯数 {N}  リード {N}  歯先円 φ{N}  歯底円 φ{N}", "Lobes {0}  Lead {1}  Tip dia. φ{2}  Root dia. φ{3}"),
    (rf"胴 t{N}", "Shell t{0}"), (rf"鏡 2:1 半だ円 t{N}", "2:1 ellipsoidal head t{0}"), (rf"N3 {N}A 高さ {N}", "N3 {0}A, height {1}"), (rf"φ{N} 内径", "ID φ{0}"), (rf"軸端 φ{N}", "Shaft end φ{0}"),
    (rf"柱 (.+)、大ばり (.+)、小ばり (.+)、筋かい (.+)（JIS G 3192）", "Columns {0}, girders {1}, beams {2}, braces {3} (JIS G 3192)"),
    (r"床 (.+)", "Floor: {0}"),
    (rf"手すり 高さ {N}、中段・つま先板 100 付き（JIS B 9713-3）、はしご（JIS B 9713-4）", "Handrail height {0} with mid rail and 100 toe board (JIS B 9713-3), ladder (JIS B 9713-4)"),
    (rf"蹴上げ {N}×{N} 段、踏み面 {N}（踏み面＋2×蹴上げ = {N} mm。JIS B 9713-3 の目安 600〜660）", "Risers {0}×{1}, going {2} (going + 2×riser = {3} mm, JIS B 9713-3 guide: 600-660)"),
    (rf"蹴上げ {N}×{N} 段、踏み面 {N}（踏み面＋2×蹴上げ = {N} mm。JIS B 9713-3 の目安 600〜660 を外れています）", "Risers {0}×{1}, going {2} (going + 2×riser = {3} mm, outside JIS B 9713-3 guide 600-660)"),
    (rf"側板 平鋼 {N}×{N}、踏板 グレーチング 25×5@30、段鼻 しま鋼板", "Stringers: flat bar {0}×{1}, treads: grating 25×5@30, nosing: checkered plate"),
    (rf"傾き {N}°", "Slope {0}°"), (rf"{N}（{N}×{N}）", "{0} ({1}×{2})"), (rf"{N}×{N} 段", "{0}×{1} risers"),
    (rf"延長 {N} mm、支柱間隔 {N} mm 以下", "Total length {0} mm, post spacing {1} mm max."),
    (rf"支柱 {N}A、上段・中段 {N}A（一般構造用鋼管 t(.+)）", "Posts {0}A, top and mid rails {1}A (structural steel tube t{2})"),
    (rf"パネル厚 {N}（外板 鋼板 1.6・吸音材・多孔板）、目地はゴムシール", "Panel thickness {0} (1.6 steel skin, absorber, perforated liner), rubber seals at joints"),
    (rf"扉 {N} 枚（有効幅 {N}、内側から開くこと）", "Doors: {0} (clear width {1}, openable from inside)"),
    (rf"羽根 {N} 枚  厚さ {N}", "{0} blades, thickness {1}"), (rf"出口後退角 {N}°", "Backsweep {0}°"), (rf"吸込 φ{N}", "Suction φ{0}"),
    (rf"外形 {N}×{N}×{N} mm（{N} m³）", "Overall {0}×{1}×{2} mm ({3} m³)"),
    (rf"寸法の出所（±は 95% 区間）  他 {N} 件は報告書を参照", "DIMENSION SOURCES (± = 95% INTERVAL)  {0} more: see report"),
    (rf"([1-9])段 {N}A/{N}A", "Stage {0}: suction {1}A / discharge {2}A"),
    (r"([1-9])段目?(.*)", lambda m, T_: f"{_st(m[1])} {T_(m[2].strip())}".strip()),
    (r"追加支持 (.+)", "Added Support {0}"),
    (r"([1-9])列 (.+)", "Row {0} {1}"),
    (rf"管側 {N}A", "Tube side {0}A"), (rf"冷却側 {N}A", "Coolant side {0}A"), (rf"冷却水口 {N}A", "Cooling water {0}A"), (rf"吸込 {N}A", "Suction {0}A"), (rf"吐出 {N}A", "Discharge {0}A"),
    (rf"U字管 φ{N}×{N} {N} 本", "U-tubes φ{0}×{1}, {2} pcs"), (rf"ガス側 {N}A、ヘッダ t{N}", "Gas side {0}A, header t{1}"),
    (rf"層数 {N}、フィン 高さ {N}×ピッチ {N}×板厚 {N}", "{0} layers, fin height {1} × pitch {2} × thickness {3}"),
    (rf"配管（写真から）{N}", "Pipe {0} (from Photo)"), (rf"チューブ（写真から）{N}", "Tubing {0} (from Photo)"), (rf"ケーブル（写真から）{N}", "Cable {0} (from Photo)"),
    (r"(.+?)[（(]([^（(）)]+)[）)]", "{0} ({1})"),
    (r"(.+)〜(.+)", "{0} to {1}"),
)]
PUNCT = str.maketrans({"（": "(", "）": ")", "、": ",", "。": ".", "〜": "-", "　": " ", "：": ":", "＊": "*", "＋": "+", "・": "/"})
_ALT = re.compile("|".join(re.escape(k) for k in sorted(WORDS, key=len, reverse=True)) + r"|[1-9]段")


def _try(s):
    """訳せない時は None"""
    if not JP.search(s):
        return s
    if s in WORDS:
        return WORDS[s]
    for r, b in RULES:
        m = r.match(s)
        if not m:
            continue
        bad = []

        def sub(x):
            y = _try(x) if x else x
            if y is None:
                bad.append(x)
                return ""
            return y
        out = b(m, sub) if callable(b) else b.format(*(sub(x) for x in m.groups()))
        if not bad:
            return out
    o, p = [], 0                                                         # 語の並び（空白や記号で区切られていなくてもよい）
    for m in _ALT.finditer(s):
        o += [s[p:m.start()], (" ", _st(m[0][0]) if m[0][0].isdigit() and m[0].endswith("段") else WORDS[m[0]], " ")]
        p = m.end()
    o.append(s[p:])
    if any(JP.search(q.translate(PUNCT)) for q in o if isinstance(q, str)):
        return None
    r = "".join("".join(q) if isinstance(q, tuple) else q.translate(PUNCT) for q in o)
    return re.sub(r"\s+([,.)])", r"\1", re.sub(r"([(])\s+", r"\1", re.sub(r"\s+", " ", r))).strip()


@functools.lru_cache(8192)
def T(s):
    s = str(s)
    r = _try(s)
    return s if r is None else r
