# AC9 Cloth Sim 手順の補足（AI 向け）

内部線の3操作: 「ピース編集」で内部線の辺の途中を右クリックし、「線で切る」（`ac9_cloth_sim.cut_line`）・「切り開き」（`ac9_cloth_sim.spread`）・「平行な線」（`ac9_cloth_sim.parallel_line`）を使う。3操作の対象は右クリックした辺を含む内部線1本全体で、複数辺・複数線の選択は一括処理しない。別IDの線は端を接しても連結しない。切断と切り開きは外周間の開線が必要。切断は切り口の縫い目も作るため、前開きにするなら縫い目を削除する。他の通常線が切断線を横切る場合は元の型紙を保持して拒否する。端点/途中頂点は頂点用メニュー、「ピース全体」にこの3操作は無い。選択中の最後の線と右クリック対象を取り違えない。

この資料は、README.md の説明を複製しません。共通の説明は「README の『<見出し>』」と節名で参照します。ボタン・パネルの名前は画面の英語表記のままです。操作 ID は、コードの `bl_idname` で確かめたものだけを書きます。操作 ID が資料にあっても、AI に操作の権限が加わるわけではありません。

折りの案内: `docs/ja/features/fold-roles.md` を参照。型紙の形が連動中の左右ペアの内部線は追加/移動/曲線編集/削除/折り/ゴムを同じ保存対応で同期する。配置だけのUnlinkと型紙の同期は別。古い片線を準備中に見えない線で補完しない。不一致は別メッシュで保持し、古い共有形の対応不明なA/Bは理由付きで拒否する。中央軸上の線は1回、軸外のミラー像2線は各1回適用し、No Sideでは今回の対称な折りをまとめて戻す。無関係な後続の折りや頂点編集は保護する。

## 案内上の注意と画面の場所

目的: 利用者に操作を案内するときの、場所の言い方と、AI がしてよいこと・してはいけないことを決めておく。

画面の場所（新しい既定の配置。README の『画面の配置』）:

- 3D ビューのサイドバー（N パネル）の **AC9 Cloth Sim** タブ: **Setup**、**Pattern**、**Lists**、**Placement**、**Measure**。
- 右下の Properties エディタの **Tool** タブ: **AC9 Run**（常に最上段）、**AC9 Garment**、**AC9 Piece**、**AC9 Seam**（下に **Lengths & Notches** と **Blend**）、**AC9 Internal Line**、**AC9 Edges**、**AC9 Fabric**、**AC9 Interlining**、**AC9 Button**、**AC9 Measurement**。最後に触った物で切り替わる。何かを選んだのに該当パネルが出ないときは、ツールタブを開いているかを確かめる。
- サイドバーの **Lists** のタブは 5 つ（**Seams**、**Pieces**、**Fabrics**、**Collision**、**Tapes**。Experimental Features がオンなら **Fasteners** も。ボタンは試験中の機能）。一覧は見て選ぶだけで、設定は ツールタブ。
- 画面の言語: Blender が日本語表示なら、ボタンは日本語の訳で出る。案内では英語の名前と、日本語表示の利用者には画面の日本語の両方が通じるように言う（訳は `i18n_ja.py`）。
- 左のツールの列: AC9 のツールは全部（型紙のツールも **Edit Measure**・**Tape Around**・**Tape Along**・**Tape Straight**・**3D Placement** も）**Setup** の **Pattern Tools** がオンのときだけ出る。服（型紙）を初めて読み込む・描くと自動でオンになる。アドオンを入れただけのファイルには出ない。サイドバーのツールボタン（**Body** の採寸のボタンなど）を押してもオンになる。
- **Overlays**（目のボタンと一覧）: 作業画面では両方のビューのヘッダーの左端。目はビューごとに別（型紙の目＝show_overlays_pattern、3D の目＝show_overlays）、一覧はそのビューの項目と両方に描く項目（右端に鎖）だけ。作業画面の外は全項目と表示先アイコン、目は両方をまとめて切り替える。その右に使っているツールの設定と 1 行の案内（3D だけのツールは 3D ビュー、ほかは型紙ビュー。ツール設定の段は無い）。3D ビューの右端に描画の切り替えと **Blender** ボタン（座標系・回転の中心・スナップ・ギズモ・Blender のオーバーレイ・X 線。既定から変わっていると点が付く）。全部のキーは型紙パネルの「キー」。型紙のグリッドは Overlays の Pieces > **Grid**。
- 型紙は、サイドバーの **Work Screen** で出る作業画面の真ん中の 3D ビューで直す。

してよいこと: 状態・選択・モードを読む。画面を撮って見せる。次の操作と確認する点を短く案内する。状態表示の文字と `ac9_job` を読み上げ、記録する。

してはいけないこと:

- 長いモーダル処理や結果を変える処理（`ac9_cloth_sim.update_3d`、`ac9_cloth_sim.dress`（**Simulate**）、`ac9_cloth_sim.edit_frame`、`ac9_cloth_sim.delete_cache`、`ac9_cloth_sim.export_retopo`）を AI が押す・Python で呼ぶ。案内だけして本人が押す。
- 保存、ジョブのフォルダの操作（消す・改名する・手で作る）、服の形（頂点）の変更。
- 赤い塗りを見て「不良です」と言い切る。1 回の結果で細かい差の良し悪しを決める。

本人が押す前に一言添えること: 別名で保存済みか、現在形の確認は **Diagnose** で行い、変更後は再診断したか、**Fix This Frame** はフレームの再生が止まる（Ctrl+Z で再生に戻る）、**Simulate** は **Esc** か **Stop** を押すまで止まらず、フレームを残す範囲は **Keep Simulate Frames** による、**Delete Frames** で消したフレームは戻らない、**To AC9 Cloth Retopo** は画面に出ているフレームを使う。

表示名の注意: 画面にない名前を案内しない。今の名前は、**Edit Measure**（採寸の線を動かす）、**Whole Pieces**（3D でピースをクリックしてギズモ・G・R で動かす。着せる前も後も）、**Lengths & Notches**（縫い目の長さと合印）、**Particle Distance (mm)**（網目の間隔）、**Default Fabric**（生地。Weight や Bending の欄は服の設定には無い）、**Simulate**（着せる・続きから回す。**Phase Sim** と役割は **Experimental Features** をオンにしたときだけ）、**Import BOM**、**Update Seams**（BOM の枠、着装した形を保って縫い目を更新）、**Add FBX**／**Replace FBX**（BOM の枠）。画面に無い名前: Move by Hand（ボタンは無くなった。3D の **Whole Pieces** で動かす）、Live（今の **Simulate**）、Continue、Dress、Re-dress、Use Selected Pieces、Seams from BOM、Fold のボタン、Adjust、Back to Frames、Name のボタン（名前は **AC9 Piece** の欄か F2）、Center、Tape／Hold（縫い目を巻き尺に沿わせる欄は今は出ない）。

戻し方（共通）: ほとんどの操作は Ctrl+Z で戻る。

## 型紙を読み込む（Import BOM）

操作 ID: `ac9_cloth_sim.import_bom`

目的: 3D の服のソフトが書き出した `BOM.xml` から型紙と縫い目を読み込む。

前提条件:

- `BOM.xml` のファイルがある。
- 画面は **Setup** パネル（サイドバー、**AC9 Cloth Sim** タブ）。選んでいる物は問わない。

手順:

1. **Setup** の **Import BOM**（`ac9_cloth_sim.import_bom`）を押す。ファイル選択が出る。
2. `BOM.xml` を選ぶ。

期待結果: 現在のBOMの服の3D・配置・保存した配置形を破棄し、型紙が床に平らに並び、画面に「○ pieces, ○ seams」と出る。**Garment** の欄にその服が入り、**Lists** の **Seams** タブに縫い目が並ぶ。1 つの BOM に何着も入っていると、ピースは服のまとまりに分けられ、**Setup** の **Garment** の欄の下にまとまりごとの行が出る。縫い目の相手はまとまりの中で決まる。BOM の Hole の形はピースから切り抜かれ、共用の線でピースを自分に縫う偽の縫い目は取り込まれない。

制限・してはいけないこと: BOM には 1 着より多いピースが入っていることがある。使うピースの選び方とまとまりの直し方は「使うピースを選ぶ」の節。読み込みに失敗すると「Could not read the BOM: …」と出る（ファイルの種類が違う可能性）。

戻し方: Ctrl+Z。旧版Textへの切り替えだけでは破棄した3D・配置は復活しない。別服・外部jobファイルは保持する。

## 着装した形を保ってBOMの縫い目を更新（Update Seams）

操作 ID: `ac9_cloth_sim.seams_from_bom`

Setup の BOM の枠の「縫い目を更新」を押す。まだ FBX を読んでいなければ、BOM と同じフォルダに 1 本だけある FBX で決める。それ以外は保存された読み込み元BOMを使い、全ピースの型紙・識別子・辺/内部線参照の互換性を確認し、縫い目と自動分類だけを更新する。着装した形・配置・オン/オフ・凍結・物性・役割・折り・手動分類/縫い目は保持する。型紙変更、消える縫い目の参照/手設定、改名した群の曖昧な統合/分割があれば変更せず理由を表示する。続くSimulateが新しい縫い目を使う。新規Importは3D/配置を破棄する別操作なので、更新の代わりに案内しない。

## FBX で縫い目を決める（Add FBX）

操作 ID: `ac9_cloth_sim.read_drape`（読み込み時は `ac9_cloth_sim.import_bom` の `drape_fbx`）

BOM の番号を何枚ものピースが共有すると（何着も集めた服・別ファイルの部品）縫い目が別のピースに付く。BOM と一緒に書き出した服の FBX で相手を決める。FBX の UV の書き出し設定は問わない（ピースを 1 枚ずつ大きさと形で探す）。BOM と同じフォルダに 1 本だけ置けば **Import BOM** が自動で読む（0 本・2 本以上・別の服の FBX のときは読まず、BOM の枠に理由が 1 行出る）。読み込み済みなら BOM の枠の **Add FBX**（読んだ後は **Replace FBX**、着装した形・配置は保持）。結果は BOM の枠に「FBX: ○ / ○ seams」。FBX で決まった縫い目は長さに関係なくオン。FBX の上で 1.5〜10 mm 離れた縫い目（浮いたポケットなど）は距離の印付きでオフ。FBX に無いピースは BOM の番号から。FBX なしでは両側の長さが 1.43 倍以上ちがう縫い目はオフ＋印（ギャザーなら縫い目を選んでオン）。FBX が無ければ F3 では直らないことが多い: **Edit Seams** で消す／オフ、**Add Seam**。

## 型紙を読み込む（Import DXF）

操作 ID: `ac9_cloth_sim.import_dxf`、`ac9_cloth_sim.export_dxf`、`ac9_cloth_sim.import_svg`

目的: DXF-AAMA 形式の型紙を新しい服として読み込む。または今の型紙を DXF で書き出す。

前提条件: DXF-AAMA のファイルがある。書き出しは型紙が読み込まれていること。

手順:

1. **Setup** の **Import DXF** を押し、ファイルを選ぶ。
2. 書き出しは **Export DXF** を押し、保存先を選ぶ。

期待結果: 外周、角、内部線、合印、ピース名が入った新しい服ができる。報告に、読まなかったもの（地の目線、内側の切り抜き、ほかのサイズ）の数が出る。

制限・してはいけないこと: 縫い目は DXF に入らないので、読んだ服には縫い目が無い。縫い目の付け方は「縫い目を付ける・直す」の節。今の服のピースを差し替える読み方は無い。

SVG（描画アプリで描いた型紙など）は **Setup** の **Import SVG**。ほかの線の中にない閉じた線が 1 枚のピース、仕上がり線を囲む裁断線は読まない、外周に触れる 15 mm 以下の短い線が合印。大きさが px か単位なしのファイルは、ファイルを選ぶ画面の **Units**（Auto／Point／Pixel／Millimeter）で 1 単位を選べる。報告の「1 unit = ○ mm」で大きさを確かめる。縫い目は無い。

戻し方: Ctrl+Z。

## 型紙を読み込む（From Mesh）

操作 ID: `ac9_cloth_sim.from_mesh`、`ac9_cloth_sim.new_pattern`

目的: BOM の無い、Blender で作った服のメッシュから、型紙と縫い目を作る（UV の島 1 つが 1 ピース、2 つの島が接する辺が縫い目）。

前提条件:

- 画面: 3D ビュー、オブジェクトモード。
- 選ぶ物: 服のメッシュを **Setup** の **Mesh** の欄に入れる（`scene.ac9_cloth_sim.from_mesh_object`。空ならアクティブなオブジェクト。体とは別のオブジェクト）。**Placement** の **Body** に体が選ばれている（無いと **From Mesh** は灰色）。
- 服は厚みの無い面 1 枚で、袖口や裾は開いている。UV シームを入れて展開済み。
- 体は、まっすぐ立って −Y を向いている。

手順:

1. **Placement** の **Body** に体を選ぶ。
2. 服のメッシュを選ぶ（アクティブにする）。
3. **Setup** の **From Mesh**（`ac9_cloth_sim.from_mesh`）を押す。

期待結果: 床に平らな型紙が並ぶ。着た状態の服 `AC9_Garment_<名前>` ができ、元のメッシュは非表示になる。「○ pieces, ○ seams」と、体の中に入っている点の数が出る（入っている点は赤く塗られる）。続けて **Simulate** で落ち着く。

制限・してはいけないこと: 作った形のままで、布として落ち着いていない。UV が無いと UV が無い旨のエラーで止まる。体より先に服のメッシュだけを選んでいると押せない。

戻し方: Ctrl+Z。元のメッシュは非表示になっているだけなので、Outliner で表示し直せる。

空の服から描き始めるときは **Setup** の **New Garment**（`ac9_cloth_sim.new_pattern`）。

## 使うピースを選ぶ

操作 ID: `ac9_cloth_sim.select_garment`、`ac9_cloth_sim.rename_garment`、`ac9_cloth_sim.garment_from_selection`、`ac9_cloth_sim.piece_state`、`ac9_cloth_sim.invert_piece_selection`、`ac9_cloth_sim.enable_all_pieces`、`ac9_cloth_sim.refresh`

目的: BOM に入っている、1 着ぶんより多いピースから、使うピースだけを on にする。服のまとまりの分け方が違えば直す。

前提条件: 型紙が読み込まれている。画面は **Setup** パネルと ツールタブの **AC9 Piece**。

手順:

1. **Setup** の **Garment** の欄の下の、使うまとまりの行（`<名前> (on の数/ピースの数)`、`ac9_cloth_sim.select_garment`）を押す。そのまとまりのピースが選ばれる（Shift で足す）。まとまりが 1 つだけなら行は出ないので、3D ビューで使うピースを選ぶ。
2. ツールタブの **AC9 Piece** の **State** で **Active**（`ac9_cloth_sim.piece_state`）。
3. **State** の行の **Invert Selection**（`ac9_cloth_sim.invert_piece_selection`）で残りを選び、**Off**。
4. まとまりの分け方が違う（オレンジの行、縫い目が別の服のピースや自分自身に付いている）ときは、まず **Update Seams**（`ac9_cloth_sim.seams_from_bom`）。手動分類の訂正が必要な場合だけ正しい 1 着ぶんのピースを選びF3の **Garment from Selection**（`ac9_cloth_sim.garment_from_selection`）。そのまとまりと元のまとまりの BOM の縫い目が作り直される。名前は行の鉛筆（`ac9_cloth_sim.rename_garment`）。
5. 全部を戻すときは、2D でピースを全部選んで State の **Active**。

期待結果: 使うピースだけが on（`13 / 20 pieces on` のように数が変わる）。off のピースは灰色の半透明になる。ピースの on／off では縫い目は変わらない。

制限・してはいけないこと: 状態のボタンは左右の対を一緒に変える（片側だけは Ctrl＋クリック）。F3の **Garment from Selection** はピースを選んでいないと「Select pattern pieces in the viewport first」と出て何も起きない。`ac9_cloth_sim.use_selected_pieces` はスクリプト用に残っているが画面には無いので、案内しない。型紙データの JSON を自分で書き換えたときは **Reload Spec**（`ac9_cloth_sim.refresh`）を押す。JSON が壊れていると赤い「The spec text is not valid JSON」が出る。

戻し方: 全部選んで State の **Active**、または Ctrl+Z。

## 型紙を直す（Whole Pieces・Edit Pieces）

操作 ID: `ac9_cloth_sim.use_tool`（ツールに切り替える。`tool` にツールの ID。Whole Pieces は `transform_pattern_tool`、Edit Pieces は `edit_pattern_tool`、どちらも頭に `ac9_cloth_sim.` を付ける。ツールの ID で、操作 ID ではない）、`ac9_cloth_sim.edit_pattern`（Edit Pieces に切り替える操作）、`ac9_cloth_sim.pattern_transform`（G・R・S、`mode='MOVE'|'ROTATE'|'SCALE'`）、`ac9_cloth_sim.pattern_edit`（K・X・C・N のキー）、`ac9_cloth_sim.pattern_drag`、`ac9_cloth_sim.pick_piece_under`（ダブルクリック）、`ac9_cloth_sim.context_menu`（何もしていないときの右クリック）、`ac9_cloth_sim.sync_3d`（Update 3D）、`ac9_cloth_sim.set_gap`、`ac9_cloth_sim.pattern_rotate`、`ac9_cloth_sim.pattern_scale`、`ac9_cloth_sim.duplicate_pieces`、`ac9_cloth_sim.symmetrize`、`ac9_cloth_sim.parallel_line`、`ac9_cloth_sim.add_dart`、`ac9_cloth_sim.move_dart`、`ac9_cloth_sim.spread`、`ac9_cloth_sim.cut_line`、`ac9_cloth_sim.piece_label`、`ac9_cloth_sim.mirror_copy`、`ac9_cloth_sim.symmetric_edit`、`ac9_cloth_sim.delete_piece`、`ac9_cloth_sim.delete_selected`、`ac9_cloth_sim.restore_pieces`

目的: 型紙の形を直す。既定の3D Follows Editsオフでは、調整した形と着装した服への反映はUpdate 3Dまたは次のSimulateまで待つ。オンなら編集ごとに写る。反映と物理計算は別。人向けの正本はdocs/ja/features/pattern.md。

前提条件:

- 画面: 型紙を見る 3D ビュー（サイドバーの **Work Screen** で出る作業画面の真ん中）。オブジェクトモード。
- 型紙が読み込まれている。ツールは **Pattern** パネルの **Whole Pieces**と **Edit Pieces**（または左の列。**Pattern Tools** がオンのとき）。
- ツールは 2 つに分かれている（2026-10-28〜29）。**ピースを丸ごと動かす・回す・拡大縮小するのは Whole Pieces。角・辺・内部線の点を動かすのは Edit Pieces。** Edit Pieces でピースの内側を引くと箱選択になり、ピースは動かない。利用者が「ピースが動かない」と言ったら、まず持っているツールを確かめる。

手順:

1. ピースごと動かす: **Pattern** の **Whole Pieces** を押してツールを持つ。ピースか内部線をクリックで選び（Shift で足す、何も無い所から引くと箱）、ドラッグで動かす。G（移動）・R（回す）・S（拡大縮小）は選んだ物の真ん中を基準にする。Shift+D（そのまま複製）、F2（名前）、X／Delete（選んだ物を消す）。3D のギズモは移動か回転の片方ずつ出る（ツールのヘッダーの **Gizmo** か W で切り替え）。
2. 形を直す: **Pattern** の **Edit Pieces** を押してツールを持つ。型紙の上で、角・辺・取っ手・内部線（端・途中の点・線全体）をドラッグする。クリックで選び、Shift＋クリックで足すと、選んだ全部を一緒にドラッグできる。ダブルクリックでピース全体を選ぶ。ドラッグ中は X／Y で軸、Shift で 0／45／90°、数字で長さ、Ctrl で吸着を切る。G／R／S（選んだ角・辺・線）、K（辺か内部線に点を足す）、C（辺か内部線の区間をカーブ／直線）、N（合印）、Shift+D（そのまま複製）。S は拡大・縮小だけ。ダーツを足す・動かす、切り開き、線で切る、平行な線は右クリックのメニューにだけある（右クリック＝カーソルの下の物にできることの全部、キーは近道）。ツールのヘッダーにはカーソルの下の物のキーだけが出る。全部は **Pattern** パネルの **Keys**（2 つのツールの両方）。
2b. 何もしていないときの右クリックは、カーソルの下の物のメニュー（`ac9_cloth_sim.context_menu`）。右クリックした物が先に選ばれ、項目はキーやボタンと同じ操作を呼ぶ。操作の途中の右クリックは取り消し。
2c. **AC9 Run** の **3D Follows Edits**（シーンのプロパティ `follow_edits`、既定オフ）が外れている間は、型紙の直しは 3D に写らずに待つ（`sync_pending` が真、**Update 3D** が赤）。**Update 3D**（`ac9_cloth_sim.sync_3d`）か、次の **Simulate** で写る。
3. 距離をそろえる: 選んだ内部線・辺の ツールタブに周りまでの距離が並ぶ。距離は表示だけで、「数値入力…」（`ac9_cloth_sim.set_gap`）の小窓で、今の位置からの X・Y か、周りまでの距離を入れて動かす。
4. **AC9 Piece** → **Pair** の **Pattern Shape** は、青い Linked を押すと Unlinked になり、現在の形を保って左右を別々に編集できる（`ac9_cloth_sim.pattern_pair_link`）。再連動では選択側を残し、確認画面に出た相手の外形をミラー形状へそろえる。`ac9_cloth_sim.restore_pair` も同じ保持処理で、`source` と `other` を指定できる。内部線・生地・ピースID・縫い目参照を保持し、領域外の付属物や対応不明のファスナーは無変更で拒否する。利用者へは確認画面を通して案内する。自動実行では本人が指定した基準側と書換対象を固定し、画面の選択を推測しない。型紙の形と3D配置の連動は独立し、ミラーコピーも既存2枚のPairも同じ操作。**Mirror Copy**（`ac9_cloth_sim.mirror_copy`）は新しい写しを縫い目ごと作る別操作。
5. そのままの複製は **Selected Pieces** の **Duplicate** か Shift+D（`ac9_cloth_sim.duplicate_pieces`）。ミラーにせず、左右ペアにもしない。複製したピースどうしの縫い目だけ一緒に写る。型紙ビューではコピーがマウスに付き、クリックで確定する。確定前のEsc/右クリックは複製自体を取り消し、確定後はUndo 1回で戻す。型紙上の位置指定と3D配置は別で、複製は3D未配置なのでPlaceで置く。
6. 左右対称の 1 ピース（1 枚で裁つ前身頃など）は ツールタブ **AC9 Piece** の **Symmetric Edit**。Rectangle／Ellipse のツールのヘッダーのチェック（既定オン）で、描いたときからオンにもできる。オンのままなら K・X・N、内部線（描く・動かす・消す）・折り・ダーツ・切り開き・縫い目も反対側へミラーで入る（中心線をまたいで自分のミラーになる線は 1 本）。角を隣の角に落とすと 1 点にまとまる。中心線は `mirror_axis`（中心 x, y と角度）に持ち、R で回すと一緒に回る。中心線で切ると左右ペアでない 2 枚になる。崩れたら隣の **Symmetrize**（`ac9_cloth_sim.symmetrize`、`keep='LEFT'|'RIGHT'`、既定 LEFT）で反対側を作り直す。
7. 外周の辺か内部線に平行な内部線は右クリックの Parallel Line（`ac9_cloth_sim.parallel_line`、先に小窓。`distance` m・`count` 本・等間隔。辺なら `piece`・`edges` はカンマ区切りの辺 ID で内側へ、隣り合う辺は 1 本の線。内部線なら `line` に線 ID、`flip`・`both` で側、`extend` で端を外周まで）。新規平行線は元の区切り点を保持し、曲線は最初から取っ手付きでC変換不要。形の再現に必要な補助点は追加する。外角は接線の直線延長、内角は曲線を交点で切り詰める。距離が大きすぎる折り返しは拒否する。旧版の平行線は自動復元せず元線から再作成。 外周越えはプレビューで理由を示し適用を止める。対称編集中で元の端が中心軸につながる場合、外周までONでもその端は中心軸で止める。元の半分で軸と外周へつなげない距離は拒否。
8. ピースの名前は ツールタブの **AC9 Piece** のいちばん上の欄か F2（`ac9_cloth_sim.piece_label`）。

期待結果: 型紙の形が変わる。着装した服・調整した形へは、**3D Follows Edits** が外れていれば（既定）次の実行（Simulate など）か **Update 3D** でまとめて写り、押されていればその場で写る。調整した形も同じ反映時点で更新する。3D Follows Editsがオフの間は、型紙編集だけで即時更新されるとは案内しない。写したか・写せなかった理由は Run の状態行に「Pattern edit: …」として残る。ピースを動かす・回すだけでは着装した服は動かない。写せない形は、理由が出て止まる。続けて **Simulate**（「シミュレーションする（Simulate）」の節）で落ち着く。

制限・してはいけないこと: 型紙のピースのオブジェクトは鍵が掛かっている。Blender の G／R／S や標準の編集で動かさない。型紙データを JSON で直接変えると、着装した服へ写せずエラーになることがある。Blender の標準の X でピースのオブジェクトだけが消えたときは、**Lists** の **Pieces** タブの **Restore N Deleted Object(s)**（`ac9_cloth_sim.restore_pieces`）で戻す。

戻し方: Ctrl+Z。

## 型紙を描く（Draw Piece・Internal Line・図形）

操作 ID: `ac9_cloth_sim.draw_piece`、`ac9_cloth_sim.draw_line`、`ac9_cloth_sim.draw_shape`、`ac9_cloth_sim.delete_internal`、`ac9_cloth_sim.cut_out`（Convert to Hole／Fill Hole）、`ac9_cloth_sim.clone_shape`（Clone as Pattern。`sew=True` で +Sew）

目的: 新しいピース、内部線、長方形・楕円のピースや内部線を描く。

前提条件: 型紙の見える 3D ビュー。**Pattern** の **Piece** と **Internal** の各ボタン（または左の列）。内部線は既存のピースの上。

手順:

1. **Piece** の **Draw**（角を順にクリック、最初の角か Enter で閉じる）、**Rectangle**、**Ellipse**。
2. **Internal** の **Line**（ピースの上で点をクリックして Enter。3 点以上の後に最初の点をクリックすると閉じた図形）、**Rectangle**、**Ellipse**。
2b. 閉じた図形では、ツールタブの **AC9 Internal Line** と右クリックのメニューに **Convert to Hole**（中を穴にする、もう一度で埋める。外周に触れる・交わる、ほかの穴と重なる、折り・ゴムの付いた図形は断られる）、**Clone as Pattern**（同じ形の新しいピース。生地は元のピース、縫い目なし、置かれていない、元のピースの右）、**Clone as Pattern (+Sew)**（さらに新しいピースの辺を図形に縫い付け、元のピースが置いてあれば 3D でもその上に付ける）が出る。
3. 数字を打つと寸法を指定できる（シーンの長さの単位）。Shift で 15° 刻み。Backspace で 1 歩戻る。

期待結果: ピース、または内部線が型紙に増える。

制限・してはいけないこと: 内部線を描くとき、点がピースの外にあると描けない。ピースを消すとその縫い目・配置・折り線も消える（**Selected Pieces** の **Delete**、`ac9_cloth_sim.delete_piece`。確認が出る）。

戻し方: Ctrl+Z。

## 縫い目を付ける・直す

操作 ID: `ac9_cloth_sim.edit_seams`、`ac9_cloth_sim.seam_click`、`ac9_cloth_sim.seam_list_pick`、`ac9_cloth_sim.seam_move_side`、`ac9_cloth_sim.seam_notch`、`ac9_cloth_sim.add_seam`、`ac9_cloth_sim.add_seam_mn`、`ac9_cloth_sim.match_length`、`ac9_cloth_sim.seam_edit`、`ac9_cloth_sim.seam_path`、`ac9_cloth_sim.seam_path_part`、`ac9_cloth_sim.pick_seam`、`ac9_cloth_sim.blend`、`ac9_cloth_sim.match_notches`、`ac9_cloth_sim.notches_from_bom`、`ac9_cloth_sim.close_dart`、`ac9_cloth_sim.fold_dart`

目的: 縫い目が正しいか確かめ、足し、直す（README の『Seams（縫い目）』）。

前提条件:

- 画面: 縫い目の選択と端のドラッグは、型紙の見える 3D ビューで **Edit Seams** を持って行う。着装した服の上でも 3D の縫い目の線は選べる。
- 縫い目を選ぶと、ツールタブに **AC9 Seam** が出る。

手順:

1. **Lists** の **Seams** タブで行を押す（`ac9_cloth_sim.seam_list_pick`）か、**Edit Seams** で型紙の縫い目をクリックして選ぶ。Shift＋クリックで何本も選べ、そのときは **On**／**Off** と **Delete** だけが全部に効く。
2. 長さの差を直す: **AC9 Seam** の **Fit the length of** の、直したい側の **A** か **B**（`ac9_cloth_sim.match_length`）。どちらがどのピースかは、上の A・B の行と型紙の札で見る。
3. ねじれて縫われる: **Flip the direction of** の、その側の **A** か **B**（`ac9_cloth_sim.seam_edit` の FLIP_A／FLIP_B）。
4. 警告の確認: **Confirm**。縫わない: **Off**（戻すのは **On**）。消す: **Delete**。いずれも `ac9_cloth_sim.seam_edit`。
5. 縫い目を足す: **Add Seam**（`ac9_cloth_sim.add_seam`）で、片方のピースの始点・終点、次に相手のピースの始点・終点をクリックし、Enter。片側が複数区間なら **Add Seam (M:N)**（`ac9_cloth_sim.add_seam_mn`）で、側 A の区間を打って Enter、側 B も同じく Enter。
6. 側を付け替える: **Edit Seams** で M（`ac9_cloth_sim.seam_move_side`）。向きを逆にするのは F。
7. 合印: N（`ac9_cloth_sim.seam_notch`、Ctrl+N で片側）。**Lengths & Notches** の **Lay the notches of** の **A**／**B**（`ac9_cloth_sim.match_notches`）、BOM の合印は **Notches from BOM**（`ac9_cloth_sim.notches_from_bom`）。
8. 引き寄せ方: **Pull**（`ac9_cloth_sim.seam_path`。**Straight** か **Round: …**）、**Part**（`ac9_cloth_sim.seam_path_part`）。
9. 縫い目の折り: **AC9 Seam** の **Fold Angle**（角度、`scene.ac9_seam_fold_angle`）・**Direction**（Mountain／Valley、回るピースの表から見て、`scene.ac9_seam_fold_dir`）と、回るピースの **Turns**（`scene.ac9_seam_fold_turn`）。符号つきの `scene.ac9_seam_fold`（＋＝Mountain）でも書ける。値を変えると調整した形がその場で折れる。角度は 2 枚のピースのあいだの角度で、相手のピースの今の形（調整した形、無ければ着装した服）に対して回るピースを回す（Tilt で先に倒してあっても、その分を足さない）。
10. ダーツの縫い目を選ぶと **Move**（`ac9_cloth_sim.move_dart`）、**Fold**（`ac9_cloth_sim.fold_dart`）、必要なとき **True Mouth**（`ac9_cloth_sim.close_dart`）が出る。縫い目の端のなめらかなつながりは **Blend**（`ac9_cloth_sim.blend`）。
11. BOM の縫い目を作り直す: BOM の縫い目は服のまとまりごとに持つ。**Setup** の BOM の枠の **Update Seams**（`ac9_cloth_sim.seams_from_bom`）で、着装した形を保持して縫い目と自動分類を更新する。手動分類は保持する。ピースの on／off では変わらない。

期待結果: 一覧の行と型紙の縫い目の色が対応し、両側の長さと差が更新される。警告アイコンは確認や直しで消える。

制限・してはいけないこと: 縫い目の付け替えは、続きから **Simulate** すると新しく縫う扱いになり、布が最初の数コマで引き寄せられる（異常ではない）。**Pull** の **Round** は試験中の機能で、部位が無いと「No body part: pulled straight」と出てまっすぐになる。縫い目の一覧から消した BOM の縫い目は、**Update Seams** を押すと戻る。縫い目を巻き尺に沿わせる欄（Tape／Hold）は今は画面に出ないので案内しない。

戻し方: Ctrl+Z。

## 使う体と置く目安を用意する（Body パネル・Detect・Edit Guides）

操作 ID: `ac9_cloth_sim.detect_guides`（ボタン名 **Detect**）、`ac9_cloth_sim.edit_guides`

目的: 体を指定し、型紙を置く目安（胴・首・腕・脚の円柱）を作る。

前提条件: アバターがまっすぐ立って −Y を向いている。

手順:

1. **Body** パネル（Tool タブ、Setup の下）の欄に体を選ぶ（スポイトか名前）。服（型紙）があれば、この時点で目安が自動で作られる。服を後から作った・読み込んだときも、体があれば自動で作られる。
2. **Body** パネルに「○ guides」とチェックが出ていれば済み。「No guides」や「Guides are from <体>」と出ていれば **Detect**（`ac9_cloth_sim.detect_guides`）を押す。
3. ずれていれば **Placement** の **Edit Guides**（`ac9_cloth_sim.edit_guides`）を押し、円柱を G・R・S で直し、**Done** を押す。腕・脚は **L/R together** がオンなら対の側も付いてくる。

期待結果: **Body** パネルに「○ guides」。円柱が 3D に出る（**Placement** の目のアイコンで切り替え）。作業画面では体は型紙のビューに出ない。

制限・してはいけないこと: 体の向きや姿勢が違うと「upright, facing -Y?」と出る。体を替えたとき、置いたピースがある服は目安を自動で替えない（「Guides are from <前の体>」と出る）。**Detect** を押すと、すでに置いてあった配置中のピースのオブジェクトは新しい目安の上に作り直しになる（手で動かした量は残る）。**Edit Guides** は **Done** を押すまで、円柱がオブジェクトのまま残る。**Done** で直したガイドと **Detect** で見つけたガイドは体のオブジェクトに既定として残り（カスタムプロパティ `ac9_guides`）、次にその体で作る服が写す。今ある別の服は変わらない。体を動かす・ポーズや形を変えた後は写さず探し直す。

戻し方: Ctrl+Z、または **Detect** をやり直す。

## 配置する（Place・Back to Flat）

操作 ID: `ac9_cloth_sim.place`、`ac9_cloth_sim.clear_placement`、`ac9_cloth_sim.unplace`、`ac9_cloth_sim.use_tool`、`ac9_cloth_sim.unlink_pair`、`ac9_cloth_sim.pair`、`ac9_cloth_sim.swap_sides`

目的: 型紙のピースを体のまわりの円柱に置く。円柱の無い所では平らに置く（バッグなど体の無いもの）。

前提条件:

- 画面: 3D ビュー（作業画面の左の 3D ビュー）。オブジェクトモード。
- 円柱に置くときは目安がある（**Body** パネルに「○ guides」）。平らに置くだけなら体もガイドも要らない。
- 置くピースが選ばれている。

手順:

1. 左の列の **3D Placement**（または **Placement** の **3D Placement** ボタン。`ac9_cloth_sim.use_tool` でツールが切り替わる）を持つ。
2. 型紙のピースをクリックして選ぶ（Shift で追加）。
3. カーソルを円柱の上に持っていく（黄色に光る）。
4. 円柱の上で押し、そのまま動かして位置を決め、離す。置いたピース（3Dのミラー像ピースも）を押してドラッグすると、最初に触れた側を操作対象に固定し、押した所からの移動量だけ動かす（カーソルの下へ跳ばない）。相手だけが反対側へ従う。角度だけ・高さだけは ツールタブ AC9 Piece の Around／Height（`placement.move_placed`）。倒す角度は AC9 Piece の Tilt（spec placement の `tilt`、度。anchor を通るガイドまわりの線を軸に倒す。90 で上側が外へ水平、180 で上下逆、外へ倒れた部分は周方向に伸びる。`placement.set_tilt`）。`ac9_cloth_sim.flip_up_down` は +180。折りなど他は変えない。Esc／右クリックで取り消し。操作は `ac9_cloth_sim.place`（ツールのクリックから始まる）。
5. 円柱の無い所で押すと平らに置く（spec placement `{'guide': 'flat', 'flat': {'o': [mm], 'R': [ex, ey, n]}, 'anchor'}`）。面の上なら型紙の法線を面の法線に合わせて 2 mm 浮かせ、何も無ければ Z = 0 に上向き。刺さりは自動で直さない。平らのピースを押してドラッグすると面（地面）の上を滑る。位置・回転は ツールタブ AC9 Piece の Location & Rotation（配置中のピースのオブジェクトの変形）。
6. **Back to Flat**（`ac9_cloth_sim.clear_placement`）は、選んだピースを 3D の今の位置・向きのまま、アンカーの接平面へ平らにする（平らの placement に書き換える）。手の移動は捨てる。
   **Return to Unplaced**（`ac9_cloth_sim.unplace`）は選択必須。3D配置・手編集・保存形だけ破棄し、2D定義・折り・縫合・生地を保つ。連動ペアは両側、それ以外は選択側。計算中不可、Ctrl+Z可。再Placeまで未配置を保つ。Offは形を保持する別操作。
7. 床: Run の **Floor (Z = 0)**（`scene.ac9_cloth_sim.floor`）。Z = 0 の下に厚み 20 mm の箱を当たりとして足す（シーンには何も足さない）。体・Collision・床・他の服が何も無いと、重力の無い段だけ回して止まり 1 行で知らせる。
8. ペア: **Pair**（`ac9_cloth_sim.pair`）は形を別々、3D配置を連動して始める。ミラーコピーは両方連動して始める。**Pattern Shape**（`ac9_cloth_sim.pattern_pair_link`）と **3D Placement**（`ac9_cloth_sim.unlink_pair`）の Linked / Unlinked は別々に切り替える。解除は形・位置を保つ。配置の再連動は選択側を動かさず、相手の配置と手の移動・回転をミラーでそろえる。形の再連動は基準側と書換相手の確認が必要。**Unpair**（`ac9_cloth_sim.unpair`）はどちらの作成方法にも使え、現在形を保って相手の指定も外す。両方Unlinkedにしただけなら相手は残る。読取は `companion_state.snapshot` の `placement.pair_links`（形/配置の保存状態と全体停止）と `placement.pair_link_count`（総数）。`truncated_fields` に `placement.pair_links` があれば返却分だけで相手なしと判断しない。ミラー面は ツールタブ AC9 Piece の **Pair** の **Mirror Plane**（`ac9_cloth_sim.pair_plane`、`plane='x'|'y'`。Mirror Copy の対も Pair の対も）。Pair の対は型紙を回さず、相手がどちら向きに描いてあっても正しい向きで置く（spec の `mirror_layout`）。平らに置いた対は服の中心 `spec['center']['o']`（mm、Empty「AC9 Center: 服名」）で左右も前後もミラー、体の上の対は体の中心。中心を選択に足すのは **Select Center**（`ac9_cloth_sim.center_select`）、古いファイルの自分の面（`mirror_at`）の対を中心へそろえるのは **Align to Center**（`ac9_cloth_sim.center_align`）。置いた対の左右を入れ替えるのは **Swap Sides**（`ac9_cloth_sim.swap_sides`。対の両方が on のとき）。

期待結果: 離すと配置した形が現れ、`○ guides; ○ / ○ pieces placed`が増える。未調整なら調整した形と同じ。Simulateは表示中の形から始める。品質はDiagnoseで確認する。

制限: 着用中の選択ピースは配置から除外しBack to Adjusted Shapeを案内。Back to Flatは選択と連動ミラー像だけ平らにし、他の着装した形・型紙・縫合を保持。無選択は確認後に配置済み全部、曖昧選択は拒否。Ctrl+Z可。体の凹凸へ伸ばす/自動移動はしない。Swap Sidesは寄せ/載せ/頂点編集を再生成し、手移動と折りは場所側に残す。着用中なら調整した形に戻る。

戻し方: Ctrl+Z。

### 調整した形を整える（Part to Seam・Band on Edge・Move Outside・Settle）

操作 ID: `ac9_cloth_sim.diagnose_placed`、`ac9_cloth_sim.move_to_seam`、`ac9_cloth_sim.lay_on_edge`、`ac9_cloth_sim.move_outside`、`ac9_cloth_sim.settle_placed`

目的: シミュ前に、物理計算なしで配置を調整する。

前提条件: 画面は **Placement** パネル。整えるピースが選ばれ、シミュレーション中でない。**Move Outside** は現在の配置形・着た形をそのまま扱うため、**Back to Adjusted Shape** は不要。他の3つは整えるピース自身が配置形であること（着装した服の一部なら先に **Back to Adjusted Shape**）。相手の状態は問いません。

手順:

0. 確かめる（何も動かさない）: **診断**（Diagnose）。配置状態・シミュレーション後の現在形について、体内侵入・他布との交差・自己交差を調べる。確認済みを赤、縫合を照合できない交差候補を黄で示し、対象範囲と面数を結果に出す。面数は箇所数ではない。
1. **Part to Seam**（`ac9_cloth_sim.move_to_seam`）: 折り設定を反映し、有効な縫う点を指定相手の点へ重ね、固定して整える（Settle）。相手の形は調整した形→着装した服→円柱の順。起動後クリックで相手指定、Shiftで追加/解除、Aで全相手、Enterで適用、Escで取消。指定は今回だけでOn/Off・次Simの縫合設定は不変。移動側/追従ペアは起動時に固定表示し、相手選択でactiveは変えない。伸びは数と「オーバーレイ > 診断の表示 > 伸び」で表示。三角の潰れは拒否。伸び過ぎで形を保って近くへ運ぶ場合も、侵入/貫通が増すなら拒否。外側への補正は別途Move Outside。寄せる前の手配置・頂点編集・折りを別に保持し、反復しても基準は上書きしない。
2. 細い帯（衿リブ）を指定相手の縫い付け線に沿わせ、幅方向も含めて配置する（相手指定は1と同じ）: **Band on Edge**（`ac9_cloth_sim.lay_on_edge`）。**Experimental Features** がオンのときだけ画面に出る試験中の機能。オフなら案内しない。衿リブはふだん **Part to Seam** で縫い目の近くへ運んでから **Simulate** すれば首に沿う。
3. 重なったピースを一番外側へ出す: **Move Outside**（`ac9_cloth_sim.move_outside`）。選んだ現在形を保ち、途中の布を通り越して、重なる布の一番外から 8 mm 離れた位置へ移動します。自分・相手とも配置形／シミュレーション後の形で利用でき、縫い合わせは不要。移動先に布交差や人体侵入が残る場合は、形を変えず同じ方向へさらに移動して回避します。補正後の形から再Simできます。報告に移動量と交差の前後が出ます。既に 8 mm 以上外にあるピースは動かしません。連動ペアはミラーの相方も一緒に動きます。相方どうしの交差や表側が曖昧な折り返しなど、形を保ったまま出せない場合は理由を表示して取り消します。ペアどうしが交差している場合は、ペアの連動を切り（ツールタブ > AC9 Piece > Pair）上の方だけ選んで再実行します。
4. 体から出す・相手の側へ載せる・辺の長さを戻す: **Settle**（`ac9_cloth_sim.settle_placed`）。1 と 2 も運んだあとに同じ整えを行う。

期待結果: 調整した形が変わり、残った所は赤く示される。Part to Seam の報告は 1 ピース 1 行で、相手の名前・隙間・伸び（赤が残れば体の中と貫く所の数）が出る。

制限: 押したときだけ動く。未選択/未配置/着用中などで使えない場合は灰色になり理由を示す。着用中ならBack to Adjusted Shapeで戻してから使う。

戻し方: Ctrl+Z。**Move Outside** は現在形に対する編集で、配置形なら **Back to Placed Shape** で手配置とともに戻せます。着た形の補正は **Back to Adjusted Shape** で元の配置形へ戻ります。

## 配置を自分で直す（Whole Pieces・Back to Placed Shape）

操作 ID: `ac9_cloth_sim.show_placed`、`ac9_cloth_sim.reset_placed`、`ac9_cloth_sim.set_pose`、`ac9_cloth_sim.mirror_pose`

目的: 調整した形をG・R・ギズモ・Edit Modeで直す。未調整でもSimulateの開始形は同じなので微調整時だけ使う。着せた後はピースのつまみで動かす。

前提条件: 配置済み・シミュ停止中。配置中のオブジェクトはPlace/Detectで作る。配置済みなのに無い場合（「No placed shapes: Place the pieces again」）は再配置か`ac9_cloth_sim.show_placed`（Make Placed Shapes、画面にボタンなし）。

手順:

1. 3D ビューのツール **Whole Pieces** で、動かすピースをクリックする（着せた後は着装した服のピースをクリックするとつまみが出る）。Shift＋クリックで足す。
2. ギズモ（W で移動と回転を切り替え）か G・R で動かす。数値で動かすなら ツールタブ AC9 Piece の Location & Rotation（操作 `ac9_cloth_sim.set_pose` も残っているが、パネルのボタンは無い）。連動したペアは相手がミラーで付いてくる。対の相手へミラーで写すのは **Mirror Placement**（`ac9_cloth_sim.mirror_pose`）。
3. 手直しを捨てるなら、そのピースを選んで **Back to Placed Shape**（`ac9_cloth_sim.reset_placed`）。選ばずに押すと全部（確認が出る）。着装した服のピースは先に調整した形に戻る。

期待結果: 選んだピースが動き、Move と Turn の値が出る。続く **Simulate** がその形から始まる。

制限: 着装後はつまみをG・Rで動かす。**Back to Adjusted Shape**で戻した/着装後に配置したピースは、つまみではなく配置中のオブジェクトが選ばれる。再生成時は頂点編集を失い、移動量は残る。廃止済み「Move by Hand」は案内しない。

戻し方: Ctrl+Z、または **Back to Placed Shape**。

## シミュレーションする（Simulate）

操作 ID: `ac9_cloth_sim.dress`（画面の **Simulate**。mode が LIVE）、`ac9_cloth_sim.log`、`ac9_cloth_sim.delete_cache`

目的: 縫って着せる。型紙を直した後・自分で直した後の形から続けて、服全体を落ち着かせる。結果ができた後に「ライブ」で布をつかんで直すこともできます。

前提条件:

- 画面: ツールタブの最上段 **AC9 Run**。
- **Body** パネルで体が選ばれ、目安があること（無いとボタンは灰色）。体が無くても、平らに置いたピースだけなら回る。
- 3Dに配置済みのピースだけを計算する。未配置のピースとそれにつながる縫い目はその回の計算から外れ、型紙のオン／オフ設定は変わらない。
- 別途入れた **NeDO Neural Physics 1.6.2** が Preferences → Add-ons で有効であること。
- テスト用の .blend は別名で保存済み。現在形の確認は **Diagnose**、形を直したら再診断する。

手順:

1. 必要なら、生地・点の間隔を **AC9 Garment** で決める（「生地を選ぶ」の節）。
2. **AC9 Run** の **Simulate** を押す。本人が押す。押したボタンが **Stop** に変わる。はじめて着せるときは調整した形から縫い目を引き寄せ、着せた後は今の形から続ける。
3. 段階を終えると自動で停止し、結果が画面に出ます。途中で **Stop** または **Esc** を押すと開始前の形が残ります。
4. 完了後に **Result** を確認します。**Keep Simulate Frames** がオンなら途中のフレームを再生できます。オフなら最後の形を残します。
5. 布をつかむときは **Live** を使います。3D ビューで Ctrl＋左ドラッグし、離して布を落ち着かせます。重力、縫い目のオン／オフ、フリーズ、対応する内部折り線の角度は Live 中に変えられます。**Stop** または **Esc** は Live の最後の完成フレームを残します。

期待結果: **Result** に完了した実行と日時、形の保存状態が出ます。


制限・してはいけないこと:

- 始まらなかったときは、状態表示に `… did not start: <理由>` が残る。型紙を JSON で直接変えて写せないとき「changed outside the drafting tools …」と出ることがある。
- 結果は回ごとに揺れる。良し悪しを1回で決めない。現在形の診断は赤が確認済み、黄が縫合未照合の交差候補。対象・件数・未検査と過去の実行時記録を分けて読む。
- ほかの服をシミュレーションすると、前の服のフレームは消えて最後の形だけが残る。**Delete Frames**（`ac9_cloth_sim.delete_cache`）は今あるフレームとそのファイルを消す（服は今の形のまま残る。戻せない。フレームが無いと灰色で、押すと確認が出る。AI は押さない）。**Delete Old Runs** は「設定 > ログと保存データ」にあり、.blend の隣の古い結果フォルダを掃除する（服ごとに最新1回は残る。AI は押さない）。
- 最後の形は .blend の中に残る。ジョブのフォルダが無いと **Result** は `Result: folder gone` になるが、**Simulate** はその形から続く。
- 布の無い所で Ctrl＋クリックしても何も起きない。生地と網目の間隔の変更は次の実行から効きます。
- AI は押さない。状態表示の `done:` の行、`stopped`、エラー文、**Log**（`ac9_cloth_sim.log`、**AC9 Run** の **Settings** の中）。状態表示はふだん 1 行で、全文も **Settings** の中を読み上げる。

戻し方: Simulate 中の **Stop**／**Esc** は開始前の形を残す。**Back to Adjusted Shape** で調整した形に戻す。Ctrl+Z。

## 試験中の機能（Phase Sim・ピースの役割）

操作 ID: `ac9_cloth_sim.update_3d`（画面の **Phase Sim**）、`ac9_cloth_sim.propose_roles`、`ac9_cloth_sim.set_role`、`ac9_cloth_sim.set_start`

目的: まだ試している機能。アドオンの設定（Edit → Preferences → Add-ons → AC9 Cloth Sim）の **Experimental Features** をオンにしたときだけ画面に出る。既定はオフで、利用者にはまず **Simulate** を案内する。

前提条件: **Experimental Features** がオン。ほかは **Simulate** と同じ（**Body**、目安、有効な **NeDO Neural Physics 1.6.2**）。

手順:

1. **Phase Sim**（`ac9_cloth_sim.update_3d`）: 段を追って縫い、決まった段を全部終えたら自動で止まる。正常終了時は **Keep Simulate Frames** がオンならフレームを残し、オフなら最後の形だけを残す。2回目からは現在形を使い、フレームを再生している場合だけ画面のフレームから続ける。本人が押す。
2. **Piece Roles**（N パネル）の **Propose Roles** と、**AC9 Piece** の **Role**・**Start Shape**。役割は **Phase Sim** が読む（縫う段・前の留めなど）。**Simulate** は役割を読まない（Ends を付けていない古いピースの読み替えを除く）。
3. ほかに縫い目の引き寄せ方、ピースの **Layer** が出る。

期待結果: **Phase Sim** は「done: …」と出る。正常終了時は **Keep Simulate Frames** がオンなら **Result** に `Frames: on the timeline`、オフなら `Frames: dropped (shape kept)`。

制限・してはいけないこと: 利用者が **Experimental Features** をオンにしていないときは、これらを案内しない。AI は押さない。

戻し方: Ctrl+Z。

## Back to Adjusted Shape と Fix This Frame

操作 ID: `ac9_cloth_sim.reset`、`ac9_cloth_sim.edit_frame`

目的: **Back to Adjusted Shape** は、選んだピース（選ばなければ有効な配置済みの全部）を調整した形へ戻す。「調整した形に戻す」は、シミュレーション後なら開始時に残した形（縫い目へ寄せた調整も含む）へ戻します。まだシミュレーション結果がない場合は、縫い目へ寄せる前の形へ戻し、手配置・頂点編集・折りは残します。 シミュレーションはしない。**Fix This Frame** は、画面のフレームを服の形にして再生を止め、自分で直せるようにする（スカルプトモードに入る。横の小さいボタンで編集モード）。

前提条件:

- **Back to Adjusted Shape**: 服（着せた結果、または配置中のピースのオブジェクト）がある。シミュレーション中は押せない。ピースだけ戻すなら、型紙をクリック（**3D Placement** ツール）か、**3D Placement** ツールで着装した服のピースをクリックして選んでおく。
- **Fix This Frame**: 着せた結果があり、フレームを再生しているときだけ出る（**Keep Simulate Frames** をオンにして回した後）。フレームが無いときは押す必要は無く、服を選んでそのままスカルプトで直せる。再生中にそのままスカルプトすると、赤い警告「Playing frames: …」が出る（先に **Fix This Frame**、フレームが要らなければ **Delete Frames**）。

手順:

1. **Back to Adjusted Shape**（`ac9_cloth_sim.reset`）を押す。選んだピースがあれば、そのピースだけが調整した形に戻る（パネルに「Next: ○ piece(s) from placed」）。何も選ばなければ、確認のあと服全体の結果を外す。
2. 戻したピースを、つまみで G・R で動かしてよい。
3. **Fix This Frame**（`ac9_cloth_sim.edit_frame`）を押し、スカルプトや Edit Mode で形を直す（Ctrl+Z で再生に戻る）。
4. どちらも、続けて **Simulate** を押すと、その形から続く。

期待結果: **Back to Adjusted Shape** では、押した瞬間に着装した服の中のそのピースだけが調整した形になる。**Fix This Frame** では、タイムラインを動かしても形が変わらず、`Frames: off (shape kept)` と出る。

制限・してはいけないこと: どちらもフレームの再生を止める。何も選ばない **Back to Adjusted Shape** は服全体の結果を外す（確認が出る。ジョブのフォルダは残る）。寄せる前の形がない古いファイルや、型紙・ペアが変わって復元できない場合は理由を表示し、失敗時は形と基準を保つ。復元不能を推測で補わない。変更のUndo、または手移動を捨てるBack to Placed Shapeで再配置できる。**Fix This Frame** は AI が押さない。

戻し方: Ctrl+Z（フレームの再生に戻る）。

## ピースの状態を変える

操作 ID: `ac9_cloth_sim.piece_state`、`ac9_cloth_sim.select_piece`、`ac9_cloth_sim.invert_piece_selection`、`ac9_cloth_sim.collider`、`ac9_cloth_sim.collider_select`

目的: ピースごとに **Active**、**Freeze**、**Off** を決める。ほかの服や小物を障害物にする。

前提条件: 型紙が読み込まれている。画面は **Lists** の **Pieces** タブ、またはピースを選んだときの **AC9 Piece** の **State**。

手順:

1. **Lists** の **Pieces** タブで、ピースの行の右の 4 つのアイコンを押す（行の名前を押すとそのピースが選ばれる、`ac9_cloth_sim.select_piece`）。服の行の 3 つのアイコンはその服の全ピースをまとめて切り替える（**Off** は除く）。
2. 選んだピースをまとめて切り替えるなら、**AC9 Piece** の **State**。残りを選び直すのは同じ行の **Invert Selection**（`ac9_cloth_sim.invert_piece_selection`）。
3. 障害物は、**Collision** タブの **Add** の欄（`scene.ac9_cloth_sim.collider_pick`。物を入れると登録され、欄は空に戻る）か、物を選んで **Add Selected**（`ac9_cloth_sim.collider`）、やめるのは **Remove**。登録した物は 3D ビューの **Whole Pieces** のクリックで選べる。行の名前を押すとその物が選ばれる（`ac9_cloth_sim.collider_select`）。

期待結果: ピースの状態がアイコンの押された表示と型紙の見え方（**Off** は灰色の半透明）に出る。重ね着では、結果を持つほかの服が自動で障害物になる。

制限・してはいけないこと: 状態のボタンは左右の対（ミラーのペアと **Pair** の対）を一緒に切り替える。片側だけは Ctrl＋クリック。**Off** のピースは一覧に数だけ出る。戻すときは **Edit Pieces** で灰色のピースをクリックして選び、**Active** にする（型紙の形が連動中なら、戻したピースは残った側のミラーの形にそろう）。

戻し方: 同じボタンで **Active** に戻す。Ctrl+Z。

## 生地を選ぶ

操作 ID: `ac9_cloth_sim.fabric_new`、`ac9_cloth_sim.fabric_preset`、`ac9_cloth_sim.fabric_edit`、`ac9_cloth_sim.fabric_default`、`ac9_cloth_sim.fabric_remove`、`ac9_cloth_sim.fabric_select`、`ac9_cloth_sim.interlining_new`、`ac9_cloth_sim.interlining_preset`、`ac9_cloth_sim.interlining_edit`、`ac9_cloth_sim.interlining_remove`、`ac9_cloth_sim.interlining_select`、`ac9_cloth_sim.piece_mesh`、`ac9_cloth_sim.layers_to_zero`、`ac9_cloth_sim.set_role`、`ac9_cloth_sim.propose_roles`、`ac9_cloth_sim.set_fold`

目的: 服の既定の生地、ピースごとの生地・芯地・見た目・厚み・レイヤー・点の間隔・縮み、役割、折りを決める（README の『生地と Garment の設定』）。

前提条件: 型紙が読み込まれている。服の設定は何も選ばない状態（ツールタブの **AC9 Garment**）、ピースの設定はピースを選んだ状態（**AC9 Piece**）。

手順:

1. 服の既定の生地: **AC9 Garment** の **Default Fabric**。点の間隔: **Particle Distance (mm)**。
2. 生地の一覧: **Lists** の **Fabrics** タブ。行を押すと、その生地のピースが選ばれ（`ac9_cloth_sim.fabric_select`）、ツールタブに **AC9 Fabric** が出る。そこで **Preset**（`ac9_cloth_sim.fabric_preset`）、**Edit...**（`ac9_cloth_sim.fabric_edit`）、**Make Default**（`ac9_cloth_sim.fabric_default`）、**Select Pieces**、**Delete**（`ac9_cloth_sim.fabric_remove`）。一覧の下の **New**（`ac9_cloth_sim.fabric_new`）で、既定の生地と同じ数値の生地を足す。
3. 芯地の一覧: 同じタブの下半分。行を押すと **AC9 Interlining**（**Preset**、**Edit...**、**Select Pieces**、**Delete**）。**New**（`ac9_cloth_sim.interlining_new`）で足す。芯地は服ごとの一覧で、直すとその芯地の全ピースに効く。
4. ピースの生地と芯地: **AC9 Piece** の **Fabric** と **Interlining** の欄（スクリプトからは `scene.ac9_cloth_sim.piece_fabric`、`piece_bond`）。右の鉛筆は **Edit...** と同じ画面。
5. ピースのマテリアル **Material**、厚みの表示 **Thickness**、**Layer**（0〜9。高い方を低い方の外側に保つ。全部を 0 に戻すのは右の矢印 **All Layers to 0**、`ac9_cloth_sim.layers_to_zero`）、点の間隔 **Distance (mm)**（左の矢印で服の値に戻す、`ac9_cloth_sim.piece_mesh`）、縮み **Elastic**。どれも **AC9 Piece** の欄。Layer は一時的な順序補助として、内外を確認したら停止→All Layers to 0→Simulate で再計算する。変更は次のシム開始から有効。深い食い込みの追加回復は異層の間だけで、全0の再計算では起動しない。本人の指示なしにAIが自動解除しない。
6. 役割は試験中の機能（上の『試験中の機能』）。**Simulate** の配置・巻き方は **AC9 Piece** の欄（**Ends** など）で決める。
7. 折り: 内部線を選ぶと **AC9 Internal Line**。**Fold Angle**（角度）、**Direction**（Mountain/Valley、布の表から見た方向）、**Turns**（回る側 **Side A**/**Side B**）、**Layers**（**Both**/**A only**/**B only**、片側計算なら反対側は2層目として追従）。`scene.ac9_iline_fold`は符号付き角度（＋Mountain）。値変更で調整した形を折り、左右ペアの対応線にも同じ文字を反映。相方のAは元のAのミラー側（hand=-1なら線の右）。拒否理由は`place_fold.why_not(piece,line)`。縫い目は`scene.ac9_seam_fold`（＋は回るピース表からMountain）、または`ac9_seam_fold_angle`＋`ac9_seam_fold_dir`。`scene.ac9_seam_fold_turn`のA/Bは縫い目a/bの回るピース。

期待結果: 生地の一覧と、ピースの生地の割り当てが変わる。型紙に **Color by Fabric** で色が出る。何枚か選んでいて値が違う欄は「(mixed)」と赤く出て、変えると全部に効く。

制限・してはいけないこと: 値の変更は次に **Simulate** を押したときから効く。既定の生地は消せない（先に別の生地を既定にする）。**Layer** は自動では 0 に戻らない。AI が値を変えるときは、本人が頼んだときだけにし、変える前の値を答えに書いておく。**Settings:** という赤い行が出ているときは、試験用の設定のセットが生地や **Watch** を固定していて、値を変えても効かない。

戻し方: Ctrl+Z。

### Strengthen（強化）

- 目的: 選んだピースの伸び・せん断・曲げを人が指定する倍率で硬くする。芯地とは別。
- 場所: Properties → Tool → AC9 Piece → Strengthen（強化）と Strength Factor（強化倍率）。型紙か 3D のピースを選ぶ。
- スクリプト: `scene.ac9_cloth_sim.piece_strengthen` と `piece_strengthen_factor`。現在の選択と左右の対へ同時適用。spec は `pieces[].strengthen`（未指定 false）と `strengthen_factor`（未指定 5、範囲 1〜100）。
- オン・オフと倍率は次の実行から効きます。設定は spec/.blend に残り、停止しても解除しない。Off は倍率を消さない。
- 紫の色が目印（Freeze/Off の色が優先）。倍率 1 は硬さ不変。重さ・厚みは変わらない。もう垂れているピースに掛けると、掛けた時の形を保つ（平らな型紙へ戻らない、まわりの縫い目を引かない）。倍率変更は同じ形のまま、外して掛け直すとその時の形を取り直す。高倍率は縫い寄せにも抵抗するので、必要なら解除して落ち着かせる。形が必ず改善するとは案内しない。
- 色には Overlays → Piece Colors が必要。End Taper 併用でシミュレート中に強化を実変更した回は、次のシミュレートが見た形から再構築される。見た形と属性は保存される。強化が変わらない回と、End Taper がない回の完全状態保存にはこの制限を加えない。

## 採寸する

操作 ID: `ac9_cloth_sim.measure_body`、`ac9_cloth_sim.measure_garment`、`ac9_cloth_sim.measure_reset_levels`、`ac9_cloth_sim.measure_move_level`、`ac9_cloth_sim.measure_tape`、`ac9_cloth_sim.measure_tape_remove`、`ac9_cloth_sim.measure_pattern`、`ac9_cloth_sim.measure_pattern_remove`、`ac9_cloth_sim.measure_set_target`、`ac9_cloth_sim.measure_highlight`、`ac9_cloth_sim.measure_select`、`ac9_cloth_sim.measure_delete`、`ac9_cloth_sim.measure_mirror`

目的: 体の寸法、巻き尺、服のゆとり、サイズ表の目標との差を見る（README の『Measure（採寸）』）。

前提条件:

- 画面: サイドバーの **Measure** パネル（普段は閉じている。開く）。
- **Body** に体が選ばれ、体はまっすぐ立って −Y を向いている。

手順:

1. **Measure Body**（`ac9_cloth_sim.measure_body`）を押す。表の **Body** の列が埋まる。
2. ツール箱の **Edit Measure**（`ac9_cloth_sim.measure_move_level`）で、測った線をドラッグして動かす。**Around**、**Along**、**Straight**（`ac9_cloth_sim.measure_tape`）で巻き尺を置く。Aroundは上部の「3点で指定」が既定で、3点目を合わせる間に輪を確認してクリック確定。「1点・向き指定」では従来の方向と傾きを使う。Backspace／Ctrl＋Zで未確定点を戻し、Escで今回の作成を取消。確定1本がUndo一回、Redoで復元される。AlongはEnterで残す。
3. 型紙の長さは **Size Check** の **Measure Pattern**（`ac9_cloth_sim.measure_pattern`）で、外周の 2 点をクリックする。行の × は `ac9_cloth_sim.measure_pattern_remove`。
4. 着せたあとは **Measure Garment**（`ac9_cloth_sim.measure_garment`。**Simulate** のあとは自動で測る）。表の **Cloth** と **Ease** が埋まる。
5. 目標は **Size Check** の項目名を押して数値を入れる（`ac9_cloth_sim.measure_set_target`）。
6. 採寸を選ぶのは 3D の線のクリック、または **Lists** の **Tapes** タブの行（`ac9_cloth_sim.measure_select`）。選ぶと **AC9 Measurement** が出て、**Mirror**（`ac9_cloth_sim.measure_mirror`）と **Delete**／**Back to Its Level**（`ac9_cloth_sim.measure_delete`）が使える。

期待結果: 表にシーンの長さの単位（**Setup** の **Units**: mm／cm／m／in、`ac9_cloth_sim.set_units`）の値が出る。**Cloth** は服が覆っていなければ「open」。項目名（`ac9_cloth_sim.measure_highlight`）を押すと、体のどこで測ったかが光る。

制限・してはいけないこと: **Measure Garment** は画面に出ているフレームを測る。途中のフレームを測ると「Cloth: frame N」と出る。**Tape Straight** は体から離れる所があるので、縫い目を沿わせる相手にはならない。

戻し方: 巻き尺は **Delete**。表の右下の戻しアイコン（`ac9_cloth_sim.measure_reset_levels`）で測った線の位置が最初に戻る。Ctrl+Z。

## To AC9 Cloth Retopo

操作 ID: `ac9_cloth_sim.export_retopo`

目的: 着装した服から、Cloth Retopo に渡す Guide `AC9_Guide_<服の名前>` を作る。

前提条件:

- 着せた結果がある（無いとボタンは灰色）。
- 画面: **AC9 Run** の **Settings** を開く（折りたたまれている）。
- タイムラインを最後のフレームにしてある（画面に出ているフレームが使われる）。

手順:

1. タイムラインを最後のフレームに合わせる。
2. **Settings** の **To AC9 Cloth Retopo**（`ac9_cloth_sim.export_retopo`）を押す。本人が押す。

期待結果: 画面に、頂点数と、縫い目がどれだけ開いていたか（閉じる前）が出る。Cloth Retopo が有効なら、その Guide に自動で設定される。

制限・してはいけないこと: 同じ名前の Guide があれば作り直される。途中のフレームで押すと、そのフレームの形で Guide ができる。AI が押さない。

戻し方: Ctrl+Z。

## 症状から探す

README の『うまく動かないとき』の表を土台に、今のコードの表示で確かめ直した補足です。

最初に見ること（画面で見えるものだけ）:

| 症状 | 最初に見ること | してよいこと | しないこと |
|---|---|---|---|
| ツールタブに **AC9 Run** や **AC9 Garment** が無い | Properties エディタが ツールタブか。 | 場所を案内する。 | Preferences を AI が書き換える。 |
| **Simulate** が灰色 | **Body** パネルの体と、ガイドの本数の行。 | **Body** パネルで体を選ぶ、無ければ **Detect** を案内する。 | 体を選び直して押す操作を AI がする。 |
| NeDO が無い、無効、または版が合わない | Preferences → Get Extensions / Add-ons | 対応する NeDO 1.6.2 ZIP をディスクから入れて有効にするよう案内する。読み込めない場合は NumPy 版を案内する。 | ユーザーの環境を推測する。 |
| 診断の位置印が出ない | オーバーレイと「表示：問題箇所」、診断の対象範囲・結果時刻・失効表示を確認。黄は縫合未照合の候補で、赤の確認済みと区別する。 | 古い結果なら再診断。現在の診断結果・各ビューの対象・マーカー投影位置を分けて確認する。 | Watchの設定が手動診断の前提だと言う。未検査や候補を0件・問題なしと説明する。 |
| 赤が出た | 状態表示の「the first (marked red): …」を書き写し、その場所の画像を撮る。 | 画像を見せ、本人に判断してもらう。 | 「異常です」「不良です」と言い切る。 |
| 布が交差した・巻き込んだか知りたい | **AC9 Run** の **Settings** の **Log**（`ac9_cloth_sim.log`）の `guard` の行。 | ログを読み上げる。 | 件数の意味を断定する。 |
| フレームが動かない・**Fix This Frame** が出ない | **Fix This Frame** か **Back to Adjusted Shape** の後、または **Keep Simulate Frames** がオフで回した後（フレームが無い）なら正常。 | 正常と伝える。Ctrl+Z でフレームの再生に戻る。 | 押していないのに動かないなら、古い .blend や一時フォルダの消失を疑い、記録して知らせる。 |
| 衿が裏返る・つなぎ目がねじれる | **AC9 Piece** の欄（**Ends** など）、**Flip the direction of**、配置。 | 欄と配置を見せる。自分で直すなら（フレームを再生中は先に）**Fix This Frame**。 | 画面から変えられない縫う順番や置く角度を、勝手に変える。 |
| 新しい服が最初から崩れる | その場で **Esc**。どの段・何コマ目か。 | 状態表示を記録する。 | **Esc** を AI が押すこと自体は案内に留め、押させる。 |
| 最後の段で服がずっと動き続ける | 状態表示の段名と、最後の数コマで動いているか。 | **Esc** か **Stop** で止める案内。 | 計算の設定の変更。 |
| 結果が回ごとに違う | 同じ設定でも揺れる。 | 何度か回して見るよう案内する。 | 1 回で良否を言う。 |
| 結果の形が残っていない | **AC9 Garment** の **Result** の `Shape:` の行 | 保存（Ctrl+S）を案内する。 | AI が保存する。 |
| 画面の表記が資料と違う | アドオンが古く読み込まれたまま。 | Blender の再起動を案内する。 | 資料の名前を作って案内する。 |

利用者がお知らせするときに添えてもらうもの: 状態表示の `done:` の行（または `stopped` とエラー文）、押したボタンと入れた値、**Log** の内容、保存した .blend。数値は、利用者の画面で確かめた値と、開発側の実測を混ぜない。


### 折りの設定が効くとき

人向け正本: docs/ja/features/fold-roles.md。内部線の角度・方向は、調整した形ではTurnsがA/Bのときだけ片側を倒す。指定なしでも、開始前に角度があれば計算の折り目になる。内部線/縫い目の角度・方向、内部線Taperを実行中に変えられるのは、開始時に角度が0°でなかった線だけ。0°から新しく折る場合は、本人が停止して設定し再実行する。TurnsとLayersは実行中変更不可。Taperは角度ではなく長さで、ピース内に止まる端だけをなだらかにし、外周の端には効かない。両端が外周なら欄は出ず、現在角0°では無効。実行中の強化オン/オフ・倍率は変更可能。欄のグレーと理由を確認し、AIは実行/停止や形の編集を本人の代わりに行わない。

### 表示設定の共有
型紙側のオーバーレイで3Dも調整する。対象別に並び、項目名の左のアイコン（左の枠＝型紙、右の枠＝3D）が表示先を示す。採寸の身体・衣服の採寸線と採寸テープはNパネルと同じ設定で、保存値はScene共有。名称・表示先・入口の管理はcore/overlay_policy.pyとdocs/overlay_display.md。衣服・ボディ・その他・衣服のワイヤーフレームと生地の厚みはオーバーレイではなく、3D画面のヘッダーのボタン 4 つと ▾（view_show.py、ac9_cloth_sim.view_show・scene.ac9_cloth_sim.show_garment_wire・show_thickness）。衣服はその 3D画面だけ、ボディとその他（衣服・ピース・ボディ以外: コリジョン・参考の物・未登録のアバター、カメラとライトは除く）はオブジェクトの非表示で、計算・コリジョン・採寸は変わらない。ボディをクリックするツールを選ぶとボディは表示に戻る。


## 作業前の入口と資料の場所

人向けの正本は docs/ja/before-start.md（Docusaurusの「使い始める前に」）。同じ版のインストール済み本体のLLM/README.mdと必要ならprocedures.mdをAIへ添付する。ダウンロードZIPの保持は前提にしない。作業前に.blendを別名保存し、フレームも必要なら隣のAC9_ClothSim_jobsを別途保持する。Keep Simulate Framesは既定オフ（この PC の設定）。Alt+Spaceが現在の開始/停止の既定、SpaceはBlenderの操作。既存のカスタム割当はPreferencesのHotkeysで確認。画像・動画の説明と型紙/服の外観の承認を混同しない。
