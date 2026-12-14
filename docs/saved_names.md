# .blend に保存される名前の表（自動で作る）

`tests/test_saved_names.py` が作る表（本人決定 2026-12-01、人が確かめる管理表）。アドオンが .blend に書き込む名前を 1 行ずつ持つ。
名前を変えると、それより前に保存したファイルのデータが読めなくなる（古い名前も読む処理を足さない限り）。名前を変える・意味を
変えるときは、先にこの表の行を見て、古いファイルの読み替えを足すかを決める。

- **印**: 引き継ぎ（表を作る前からある行）／新規（前回の表に無い）／種類変更・定義変更・場所変更（前回の表とその列が違う）。
  印が付くと確認日は空になる。最後に変わった日は、機械の列（種類・定義・使う場所）が前回と違った日。確認日を書いた行は、行が変わらない限り印が消えたまま。公開前の関門は印が 0 で通る。
- **名前・種類・定義（定数）・使う場所**は試験がソースから書く（手で直さない。ソースと違えば試験が落ちる）。使う場所の「×n」は
  そのファイルで使っている箇所の数。**意味・旧名・確認日**は確かめた人（担当の AI）が書き、作り直しても残る。
- **初めて出た版・最後に変わった版**は道具が書く。開発中に足した・変わった行は「未公開」、公開する版を確定するときに番号へ置き換わる
  （出どころは `blender_manifest.toml` の version＝最後に確定した公開版）。表を作る前からある行は「0.5.0 以前」。
  初めて出た版が「未公開」の名前は、まだ誰のファイルにも入っていないので、読み替えなしで変えてよい。
- 名前の後ろの `{…}` は、その後ろに服やピースの名前などを足して作る名前（頭だけを表に持つ）。
- 種類の「（推定）」は、定数の名前からの推定で、使い方からは確かめていない。
- 表の外（ここに載らない保存される名前）: プロパティグループの中の項目名、列挙の識別子、型紙 JSON・結果フォルダの鍵、
  オペレーター・道具の bl_idname、保存形式の版番号。計算の別プロセス（`solver/`）の名前は .blend に入らない。

全 167 行・印あり 7・確認済み 160

| 印 | 名前 | 種類 | 定義（定数） | 使う場所 | 意味 | 旧名 | 初めて出た版 | 最後に変わった版 | 初めて見た日 | 最後に変わった日 | 確認日 |
|---|---|---|---|---|---|---|---|---|---|---|---|
|  | `AC9 Avatar` | オブジェクト名（推定）・コレクション名（推定） | work_screen.py:AVATAR_BODY, work_screen.py:AVATAR_COLLECTION | work_screen.py×5 | 「アバターを追加」で読み込むアバターのコレクション名と、その中の体のメッシュ名（両方とも、確かめた） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9 Button Shape` | モディファイア名 |  | button_view.py×2 | ボタンのスタイル見本オブジェクトに付ける、形を作るジオメトリノードのモディファイア |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9 Buttons` | モディファイア名 |  | button_view.py×4 | ボタンの点のオブジェクトに付ける、服の上・型紙の上にボタンを並べるジオメトリノードのモディファイア |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9 Center: {…}` | オブジェクト名（名前の頭） |  |  | 服ごとの左右の鏡の中心（人が動かせるエンプティ）。後ろに服の名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9 Cloth Sim` | ワークスペース名 | work_screen.py:NAME | work_screen.py×6 | 作業画面のワークスペース名（名前で探す）。画面のタブ名でもある |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9 Pair` | モディファイア名 |  | draft_tool.py, placed_view.py×2 | 対のピースの片側をミラーで作るモディファイア |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9 Zippers` | モディファイア名 |  | zipper_view.py×2 | ジッパーの帯のオブジェクトに付ける、服の上に置くジオメトリノードのモディファイア |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Anomaly_area` | 頂点グループ | dress.py:ANOMALY_GROUP | dress.py×3 | 着た服の、異常（体の中・交差など）が出た所の頂点グループ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Anomaly` | カラー属性・頂点グループ | dress.py:ANOMALY_ATTR | dress.py×4 | 異常の所の色（カラー属性）。古い結果では同名の頂点グループもあり、見つけたら消す | 古い結果は頂点グループ | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_avatar` | IDプロパティ | work_screen.py:AVATAR_MARK | work_screen.py×2 | 「アバターを追加」で足したコレクションの目印（名前を変えられても見つける） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_before_seam` | IDプロパティ | placed_view.py:BEFORE_SEAM_PROP | placed_view.py×24 | 縫い付け前の置いた形を残すメッシュ（偽ユーザー）の目印。どのピースのものかを持つ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_BeforeSeam_{…}` | データ名 |  | placed_view.py | 縫い付け前の置いた形を残すメッシュの名前。後ろに服とピースの名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_BtnStyle_zz_hole` | オブジェクト名・メッシュ名 | button_view.py:HOLE_OBJ | button_view.py×4 | ボタン穴の形の見本オブジェクトとメッシュ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_button_active` | Scene のプロパティ（RNA） |  | button_ui.py | ボタン編集で、今選んでいるボタンの ID |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_button_sel` | Scene のプロパティ（RNA） |  | button_ui.py | ボタン編集で、ほかに選んでいるボタンの ID（カンマ区切り） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_button_style` | Scene のプロパティ（RNA） |  | button_ui.py | 次に足すボタンのスタイル |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Button` | マテリアル名（推定） | button_view.py:MAT | button_view.py | ボタンのマテリアル（確かめた: マテリアル名） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ButtonFlat` | ノードグループ名 | button_view.py:FLAT | button_view.py×2 | 型紙の上にボタンを並べるジオメトリノードのグループ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Buttonhole` | マテリアル名（推定） | button_view.py:MAT_HOLE | button_view.py | ボタン穴のマテリアル（確かめた: マテリアル名） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ButtonPlace` | ノードグループ名 | button_view.py:PLACE | button_view.py×2 | 着た服の上にボタンを置くジオメトリノードのグループ（型紙の点を服の UV で探す） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_buttons_of` | IDプロパティ |  | button_view.py | ボタンの点のオブジェクトに付ける、持ち主の服のオブジェクト名 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Buttons_Pattern` | オブジェクト名・メッシュ名 | button_view.py:FLAT_OBJ | button_view.py×4 | 型紙の上のボタン（と穴）を見せるオブジェクト。型紙の配置のエンプティの子 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Buttons_{…}` | データ名 |  | button_view.py | 服ごとのボタンの点のオブジェクト。後ろに服の名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ButtonShape` | ノードグループ名 | button_view.py:SHAPE | button_view.py×2 | ボタンのスタイルの値から形を作るジオメトリノードのグループ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ButtonStyles` | コレクション名 | button_view.py:COLL | button_view.py×2 | ボタンのスタイル見本を入れるコレクション（シーンの外、偽ユーザー） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_center_of` | IDプロパティ | placed_view.py:GCENTER_PROP | garment_owner.py, placed_view.py×7 | 鏡の中心のエンプティに付ける、どの服の中心か（古いファイルの読み方） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_cloth_sim_measure` | Scene のプロパティ（RNA） |  | measure_tool.py | 採寸の設定（選んだ線・テープなど）の Scene のプロパティグループ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_cloth_sim_results` | IDプロパティ | view_setup.py:OWNED | view_setup.py×2 | 着た服を入れるコレクションの目印（名前を変えられても見つける） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_cloth_sim_scene_objects` | IDプロパティ | view_setup.py:SCENE_OWNED | view_setup.py×2 | 作業画面がシーン直下の物を移すコレクションの目印 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_cloth_sim_separated` | IDプロパティ | view_setup.py:SCREEN | view_setup.py×3 | 作業画面に分けた画面（スクリーン）の目印 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_cloth_sim` | Scene のプロパティ（RNA） |  | properties.py | このアドオンの設定の Scene のプロパティグループ（中の項目名は表の外） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Center` | オブジェクト名（推定） | placed_view.py:CENTER_NAME | placed_view.py×6 | 左右の鏡の中心（胴のガイドの軸）の古い共通エンプティ。服ごとの「AC9 Center: 」の前の形 | 旧名 AC9_ClothSim_Centre | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Centre` | オブジェクト名（推定） | placed_view.py:OLD_CENTER_NAME | placed_view.py×2 | AC9_ClothSim_Center の旧名（2026-10-21 までの英国綴り）。古いファイルで読む | 2026-10-21 まで | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Guides` | コレクション名 | guide_edit.py:GUIDE_COLL | guide_edit.py×6 | ガイドの編集で作る円柱のオブジェクトを入れるコレクション |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_jobs` | フォルダ名（.blend の隣）（推定） | blend_record.py:JOBS_DIR, core/old_runs.py:JOBS_DIR | blend_record.py×3, core/job_workspace.py, core/old_runs.py, job_archive.py | .blend の隣に作る、結果フォルダを入れるフォルダの名前（.blend の中ではなくディスク。名前を変えると古い .blend が結果を見つけられない） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Layout` | オブジェクト名 | pattern_view.py:LAYOUT_NAME | pattern_view.py×2 | 型紙ビューのピースを並べる親のエンプティ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Log` | テキスト名 | dress.py:LOG_TEXT | dress.py×3 | シミュレーションのログのテキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Mirror` | オブジェクト名 | placed_view.py:MIRROR_NAME | placed_view.py×5 | 対の片側を鏡で写すエンプティ（_Y は前後の対、: の後にピース） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Move` | コレクション名 | piece_move.py:HANDLE_COLL | piece_move.py×5 | ピース全体を動かすハンドル（エンプティ）を入れるコレクション |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Pattern` | コレクション名 | pattern_view.py:COLL_NAME | pattern_view.py×5 | 型紙ビューのピースを入れるコレクション |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Placed` | コレクション名 | placed_view.py:COLL_NAME | placed_view.py×6 | 3D に置いたピースを入れるコレクション |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Recovery` | コレクション名 |  | pattern_view.py | 持ち主の分からなくなったピースを退避するコレクション（隠す） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Results` | コレクション名 | view_setup.py:RESULTS | view_setup.py | 着た服を入れるコレクション |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ClothSim_Spec` | テキスト名 | store.py:TEXT_NAME | dress.py, look_reference.py, store.py×2, ui.py | 型紙と服の設定の全部を JSON で持つテキスト（服ごとに _服の名前）。アドオンのデータの本体 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_collider` | IDプロパティ | dress.py:COLLIDER_PROP, toolbar.py:COLLIDER_PROP | ahead_prepare.py, dress.py×4, live_resume.py, properties.py, toolbar.py, view_show.py | オブジェクトに付ける、次のシミュレーションで動かない当たり物にする印 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_control_basis` | IDプロパティ | control_basis.py:PROP | control_basis.py×2 | 着た服のメッシュに付ける、手で動かす制御の基準の形（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_control_owner` | IDプロパティ | control_basis.py:OWNER | control_basis.py×3, garment_owner.py | 制御の基準の持ち主の型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_control_pose_projection` | IDプロパティ | control_basis.py:POSES | control_basis.py×6 | 制御の基準を各ポーズへ写した値（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_display_hidden` | IDプロパティ | display_state.py:HIDDEN | display_state.py×4, placed_view.py×2, view_visibility.py | アドオンが一時的に隠したオブジェクトの印 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_display_was_hidden` | IDプロパティ | display_state.py:WAS_HIDDEN | display_state.py×3, placed_view.py×2, view_visibility.py | アドオンが隠す前に、そのオブジェクトがもともと隠れていたか（戻すとき使う） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
| 場所変更 | `AC9_Drape` | モディファイア名 |  | dress.py×3 | 着た服の結果のコマを再生するメッシュキャッシュのモディファイア |  | 0.5.0 以前 | 未公開 | 2026-12-01 | 2026-12-13 |  |
|  | `ac9_dressed_spec` | IDプロパティ | blend_record.py:SPEC_PROP | blend_record.py×4 | 着た服に付ける、その形を作った型紙のテキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_edit_frame` | IDプロパティ |  | dress.py, prepare_build.py×4 | 着た服に付ける、編集を始めたコマ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_flat` | IDプロパティ・メッシュ属性 | placed_view.py:FLAT_ATTR | garment_mark.py, placed_view.py×18 | 置いたピースの頂点ごとの型紙の点（mm）。型紙を直しても配置で対応させる |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_fold_before_` | メッシュ属性 | place_fold.py:BEFORE_ATTR | place_fold.py×7, placed_view.py | 折りの前の頂点の形（後ろに折りの番号）。折り直すときに使う |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_fold` | IDプロパティ | placed_view.py:FOLD_PROP | placed_view.py×6 | 置いたピースが「折り」で折られた印（人の形として残す） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_from_frame` | IDプロパティ | dress.py:FROM_FRAME_PROP | ahead_prepare.py, dress.py×8, piece_move.py×5 | 着た服に付ける、その形を取ったコマ（そこから続きを回す） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_from_sim` | IDプロパティ | placed_view.py:SIM_PROP | placed_view.py×7 | 置いたピースの形が計算の結果から来た印 | 旧名 ac9_hand | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_g0` | IDプロパティ |  | guide_edit.py×5, overlay.py | ガイドの円柱オブジェクトに付ける、作ったときのガイドの値（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
| 場所変更 | `AC9_Garment_` | 名前の頭（推定） | dress.py:GARMENT_PREFIX, garment_mark.py:GARMENT_PREFIX, toolbar.py:GARMENT_PREFIX | dress.py×11, garment_mark.py×3, live_resume.py, measure_tool.py×2, properties.py, toolbar.py×4, view_setup.py | 着た服のオブジェクト名の頭。後ろに服の名前（確かめた: オブジェクト名） |  | 0.5.0 以前 | 未公開 | 2026-12-01 | 2026-12-13 |  |
|  | `ac9_garment_spec` | IDプロパティ | garment_owner.py:GARMENT | control_basis.py, dress.py, garment_owner.py×4, operators.py, piece_move.py, selection.py×2 | 着た服に付ける、持ち主の型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_gen` | IDプロパティ・メッシュ属性 | placed_view.py:GEN_ATTR | placed_view.py×14 | 置いたピースの頂点ごとの、作ったときの世界の位置（m） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_generation_frame` | IDプロパティ | placed_view.py:GEN_FRAME_PROP | placed_view.py×11 | 置いたピースの、作ったときの座標の枠（自由に動かした後も元を辿る） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Guide_` | 名前の頭（推定） | export_retopo.py:GUIDE_PREFIX | export_retopo.py | リトポへ書き出すガイドのオブジェクト名の頭。後ろに服の名前（確かめた: オブジェクト名） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_guide_scene` | IDプロパティ |  | guide_edit.py×2 | ガイドのコレクションに付ける、作ったシーン |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_guide_text` | IDプロパティ |  | guide_edit.py×2 | ガイドのコレクションに付ける、作った型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_guide` | IDプロパティ | guide_edit.py:PROP | guide_edit.py×3 | ガイドの円柱オブジェクトに付ける、ガイドの名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_guides` | IDプロパティ | placement.py:BODY_GUIDES | placement.py×2, view_show.py | 体のオブジェクトに付ける、直したガイドと体の情報（JSON）。次の服が写す |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_hand` | IDプロパティ | placed_view.py:HAND_PROP | placed_view.py×3 | ac9_from_sim の旧名。古いファイルで読む | 計算結果の印の前 | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_handle_garment` | IDプロパティ |  | piece_move.py, selection.py | ピースを動かすハンドルに付ける、服の名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_handle_spec` | IDプロパティ |  | piece_move.py, selection.py | ピースを動かすハンドルに付ける、型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_hidden_piece_owners` | IDプロパティ | piece_hide.py:OWNERS | piece_hide.py×4 | 3D で隠したピースの、持ち主ごとの一覧 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_hidden_pieces` | IDプロパティ | piece_hide.py:KEY | piece_hide.py×3 | 3D で隠したピース（目のボタン）の一覧（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_iline_elastic` | Scene のプロパティ（RNA） |  | draft_tool.py | 内部線の欄: ゴムの率 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_iline_end_taper` | Scene のプロパティ（RNA） |  | draft_tool.py | 内部線の欄: 折りの端を細くする |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_iline_fold_angle` | Scene のプロパティ（RNA） |  | draft_tool.py | 内部線の欄: 折りの角度 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_iline_fold_dir` | Scene のプロパティ（RNA） |  | draft_tool.py | 内部線の欄: 折る向き（In/Out） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_iline_fold_layers` | Scene のプロパティ（RNA） |  | draft_tool.py | 内部線の欄: 二つ折りの層（Both/Keep A/Keep B） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_iline_fold_side` | Scene のプロパティ（RNA） |  | draft_tool.py | 内部線の欄: 動く側（A/B） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_iline_fold` | Scene のプロパティ（RNA） |  | draft_tool.py | 内部線の欄: 折りの値（表示用） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_job_generation` | IDプロパティ |  | ahead_prepare.py×2, dress.py, job_archive.py×5, measure_tool.py, overlay.py×2 | 着た服に付ける、結果の世代（同じフォルダの書き直しを見分ける） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_job_history` | IDプロパティ | blend_record.py:HISTORY_PROP | blend_record.py×3 | 着た服に付ける、書いた結果フォルダと当時の .blend の一覧（JSON）。古い実行の片付けに使う |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
| 場所変更 | `ac9_job_missing` | IDプロパティ | dress.py:JOB_MISSING_PROP | dress.py×9 | 着た服に付ける、結果フォルダが見つからなかったときの元のパス |  | 0.5.0 以前 | 未公開 | 2026-12-01 | 2026-12-13 |  |
|  | `ac9_job_recovery` | IDプロパティ |  | job_archive.py×3, measure_tool.py | 着た服に付ける、結果フォルダを退避した先 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
| 場所変更 | `ac9_job` | IDプロパティ |  | ahead_prepare.py, blend_record.py×2, build_ahead.py, companion_state.py, diagnosis.py, display_state.py, draft_tool.py, dress.py×10, export_retopo.py, job_archive.py×11, measure_tool.py, mesh_import.py, result_reference.py×3 | 着た服に付ける、結果フォルダのパス |  | 0.5.0 以前 | 未公開 | 2026-12-01 | 2026-12-13 |  |
|  | `ac9_keep` | IDプロパティ | placed_view.py:KEEP_PROP | placed_view.py×27 | 残しておいた置いた形のメッシュに付ける、ピース・服・行列・印（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_kk` | IDプロパティ | placed_view.py:KK_PROP | placed_view.py×4 | 置いたピースの頂点番号が作ったときの型紙メッシュと同じ、という印 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_laid` | IDプロパティ | placed_view.py:LAID_PROP | placed_view.py×3 | 置いたピースが「縫い目に載せる」で載せられた印（人の形として残す） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_last_config` | IDプロパティ | blend_record.py:CONFIG_PROP | blend_record.py×4 | 着た服に付ける、最後の実行の最後の段の計算設定（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_local_input_mesh` | IDプロパティ | placed_view.py:LOCAL_INPUT | placed_view.py×7 | 最初の部分の計算の前の置いた形のメッシュ（結果のメッシュが持つ） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_local_input_record` | IDプロパティ | placed_view.py:LOCAL_RECORD | placed_view.py×5 | その置いた形の記録（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_look_uid` | IDプロパティ | look_reference.py:UID_PROP | look_reference.py×9 | 見た目のマテリアルの ID（ピースからの参照を名前の変更に強くする） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_material_axes` | IDプロパティ |  | placed_view.py | 古い形式の生地の向き。見つけたら消す | 古い形式 | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_material_frame` | IDプロパティ |  | display_state.py, placed_view.py×8, shape_sync.py×2 | 置いたピースのメッシュに付ける、生地の向きの枠（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_material_frames` | IDプロパティ |  | display_state.py, dress.py | 着た服のメッシュに付ける、ピースごとの生地の向きの枠（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_material_owner` | IDプロパティ |  | dress.py | 着た服のメッシュに付ける、生地の向きの持ち主の型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_material_topology_schema` | IDプロパティ |  | shape_sync.py×6 | ac9_material_topology の形式の版 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_material_topology` | IDプロパティ |  | shape_sync.py×6 | 着た服のメッシュの面の並び（生地の領域を対応させる） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_measure_geo` | IDプロパティ | measure_tool.py:GEO | dress.py, measure_tool.py×15, operators.py, work_screen.py | 体に付ける、採寸の線の形（体のローカル、mm） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_measure` | IDプロパティ | measure_tool.py:PROP | measure_tool.py×6, work_screen.py | 体と服に付ける、採寸の値・高さの調整・テープの定義（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_mirror_plane` | IDプロパティ | placed_view.py:PLANE_PROP | placed_view.py×9 | 対の片側に付ける、鏡の面（y は前後の対） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_move_piece_ids` | IDプロパティ | core/piece_table.py:HANDLE_IDS | core/piece_table.py×2 | ピースを動かすハンドルに付ける、動かすピースの ID（JSON 配列） | 旧形式 ac9_move_pieces | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_move_pieces` | IDプロパティ | core/piece_table.py:HANDLE_NAMES | core/piece_table.py | ac9_move_piece_ids の前の形式（カンマ区切り）。古いファイルで読む | 古い形式 | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_move_record` | IDプロパティ | piece_move.py:RECORD | piece_move.py×5 | ピースを動かすハンドルに付ける、動かす前の形の記録（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_move_source` | IDプロパティ | piece_move.py:SOURCE | piece_move.py×4 | ピースを動かすハンドルに付ける、元のメッシュ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Move_{…}` | オブジェクト名（名前の頭） |  | piece_move.py | ピースを動かすハンドル（エンプティ）の名前。後ろにピースの名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_origin_shift` | IDプロパティ | placed_view.py:ORIGIN_SHIFT_PROP | placed_view.py×15 | 置いたピースの原点を見た目だけずらした量（m） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_out` | メッシュ属性 |  | button_view.py, zipper_view.py | ボタンの点ごとの体から離れる向き（ジオメトリノードが読む） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Pair` | コンストレイント名 |  | placed_view.py×7, selection.py×2, shape_sync.py | 対の片側を相手に付いていかせるコンストレイント |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_pattern_recovery` | IDプロパティ | pattern_view.py:RECOVERY_COLLECTION | pattern_view.py×2 | 退避のコレクションに付ける、持ち主の型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_pattern_spec` | IDプロパティ | pattern_view.py:OWNER_PROP | pattern_view.py×8, selection.py | 型紙ビューのピースに付ける、持ち主の型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_paused_modifiers` | IDプロパティ | dress.py:PAUSED_PROP | dress.py×4 | シミュレーション中に止めた利用者のモディファイアの一覧（戻すため） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
| 場所変更 | `ac9_piece_names` | IDプロパティ |  | blend_record.py, box_pieces.py, button_tool.py, control_basis.py×2, display_state.py×3, dress.py×12, export_retopo.py, garment_mark.py×2, garment_owner.py×2, garment_view.py, legacy_garment.py×2, look_apply.py, mesh_correspondence.py, operators.py, outside.py, overlay.py×3, piece_look.py, piece_move.py, place_fold.py, toolbar.py, view_setup.py | 着た服に付ける、ピースの名前の並び（面の ac9_piece の番号と対応） |  | 0.5.0 以前 | 未公開 | 2026-12-01 | 2026-12-13 |  |
|  | `ac9_piece_selection_owner` | IDプロパティ |  | selection.py×5 | ビューレイヤーに付ける、ピースの選択の持ち主の型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_piece_selection` | IDプロパティ |  | selection.py×4 | ビューレイヤーに付ける、選んだピース（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Piece_{…}` | オブジェクト名（名前の頭）・メッシュ名（名前の頭） |  | pattern_view.py×5 | 型紙ビューのピースのオブジェクトとメッシュの名前。後ろにピースの名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
| 場所変更 | `ac9_piece` | IDプロパティ・メッシュ属性 | pattern_view.py:PIECE_PROP | blend_record.py, box_pieces.py, button_tool.py, core/piece_table.py, display_state.py, dress.py×4, export_retopo.py, garment_mark.py×2, garment_owner.py, legacy_garment.py, look_apply.py, mesh_correspondence.py, operators.py, outside.py, overlay.py×2, pattern_view.py×11, piece_look.py, piece_move.py, placed_view.py, properties.py, toolbar.py, view_setup.py | 着た服の面ごとのピースの番号（属性）。型紙ビューのピースにはピースの名前（プロパティ） |  | 0.5.0 以前 | 未公開 | 2026-12-01 | 2026-12-13 |  |
|  | `AC9_PieceOff` | マテリアル名 | pattern_view.py:OFF_MATERIAL | pattern_view.py×2 | オフのピースを灰色に見せるマテリアル |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Placed_` | オブジェクト名・メッシュ名 | placed_view.py:PREFIX | placed_view.py×8 | 3D に置いたピースのオブジェクトとメッシュの名前の頭。後ろに服とピースの名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_body` | IDプロパティ | placed_view.py:BODY_PROP | placed_view.py, placement.py | 置いたピースに付ける、作ったときの体の指紋（体が変わったか） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_follower` | IDプロパティ | placed_view.py:FOLLOWER_PROP | placed_view.py×9 | 対の主の側に付ける、付いてくる側のピース |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_garment` | IDプロパティ | placed_view.py:GARMENT_PROP | placed_view.py×3 | 置いたピースに付ける、服の名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_key` | IDプロパティ | placed_view.py:KEY_PROP | placed_view.py×9 | 置いたピースに付ける、作ったときの型紙メッシュの指紋 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_lead` | IDプロパティ | placed_view.py:LEAD_PROP, selection.py:LEAD_PROP | placed_view.py×12, selection.py×10 | 対の付いていく側に付ける、主のピース |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_nv` | IDプロパティ | placed_view.py:NV_PROP | placed_view.py×9 | 置いたピースに付ける、作ったときの頂点数 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_org` | IDプロパティ | placed_view.py:ORG_PROP | placed_view.py×11 | 置いたピースに付ける、作ったときの基準点（mm） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_spec` | IDプロパティ | garment_owner.py:PLACED | garment_owner.py, placed_view.py×4, selection.py×2 | 置いたピースに付ける、持ち主の型紙テキスト |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed_twin` | IDプロパティ | placed_view.py:TWIN_PROP | placed_view.py×28 | 置いたピースに付ける、ミラーで作る相手のピース |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_placed` | IDプロパティ | placed_view.py:PROP, toolbar.py:PLACED_PROP | placed_view.py×39, properties.py, toolbar.py×4 | 置いたピースのオブジェクトに付ける、ピースの名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_PlacedKeep_` | 名前の頭（推定） | placed_view.py:KEEP_PREFIX | placed_view.py×3 | 残しておいた置いた形のメッシュの名前の頭。後ろに服とピースの名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
| 場所変更 | `ac9_problems` | IDプロパティ | diagnose.py:PROP | diagnose.py×10, placed_view.py×2 | 着た服に付ける、点検で見つけた問題（JSON） |  | 0.5.0 以前 | 未公開 | 2026-12-01 | 2026-12-13 |  |
|  | `ac9_record_key` | IDプロパティ | blend_record.py:KEY_PROP | blend_record.py×3 | 着た服に付ける、記録がどの結果か（ピースと頂点数） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_recovered_piece` | IDプロパティ | pattern_view.py:RECOVERY_PROP | pattern_view.py×3 | 退避したピースに付ける、元のピースの名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_reset_hidden` | 頂点グループ | dress.py:HIDE_GROUP | dress.py×4 | 一部 Reset したピースの所を着た服で隠す頂点グループ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_reset_pieces` | IDプロパティ | dress.py:RESET_PROP | ahead_prepare.py, display_state.py, dress.py×9, place_seam.py | 着た服に付ける、Reset したピースの一覧（JSON） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ResetHidden` | モディファイア名 | dress.py:HIDE_MOD | dress.py×4 | その頂点グループで着た服を隠すマスクのモディファイア |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_seam_fold_angle` | Scene のプロパティ（RNA） |  | ui.py | 縫い目の欄: 折りの角度 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_seam_fold_dir` | Scene のプロパティ（RNA） |  | ui.py | 縫い目の欄: 折る向き |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_seam_fold_turn` | Scene のプロパティ（RNA） |  | ui.py | 縫い目の欄: 倒れる側 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_seam_fold` | Scene のプロパティ（RNA） |  | ui.py | 縫い目の欄: 折りの値（表示用） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_selection_layer_uid` | IDプロパティ |  | selection.py×3 | ビューレイヤーの ID（選択を層ごとに分ける） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_settle_left` | 頂点グループ | place_settle.py:LEFT_GROUP | place_settle.py×3 | Settle で寄せきれず残った頂点のグループ（赤で見せる） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_style` | IDプロパティ・メッシュ属性 |  | button_view.py×4 | ボタンの点ごとのスタイルの番号（属性）。スタイル見本のオブジェクトにはスタイルの ID |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_sz` | IDプロパティ |  | guide_edit.py×3 | ガイドの円柱オブジェクトの、作ったときの長さの倍率 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_thickness_mm` | メッシュ属性 | export_retopo.py:THICK_ATTR | export_retopo.py | リトポへ書き出すメッシュの面ごとの生地の厚み（mm） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Thickness` | モディファイア名・頂点グループ | dress.py:THICK_MOD, dress.py:THICK_VG, placed_view.py:THICK_MOD | dress.py×11, placed_view.py×7 | 厚みを見せる Solidify のモディファイアと、その頂点グループ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ThicknessRim` | データ名（推定） | dress.py:THICK_RIM | dress.py×4 | 厚みの Solidify が縁に書く属性（確かめた: 属性名） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ThicknessShell` | データ名 | dress.py:THICK_SHELL | button_view.py, dress.py×5 | 厚みの Solidify が裏面に書く属性。ボタンのノードも読む |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_to_seam` | IDプロパティ | placed_view.py:SEAM_PROP | placed_view.py×4 | 置いたピースが「縫い目へ寄せる」で動かされた印（人の形として残す） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_uv2` | メッシュ属性 |  | button_view.py | 留めたボタンの点の、縫い付ける側の型紙の点 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_uv` | メッシュ属性 |  | button_view.py, zipper_view.py | ボタン・ジッパーの点ごとの型紙の点（ジオメトリノードが服の UV で探す） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_v` | IDプロパティ |  | button_view.py×7, zipper_view.py×2 | ジオメトリノードのグループの版（違えば作り直す） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_view_framed` | IDプロパティ | work_screen.py:FRAMED_MARK | work_screen.py×2 | 作業画面に付ける、型紙ビューを一度合わせた印（以後は利用者のまま） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_view_look` | IDプロパティ | work_screen.py:LOOK_MARK | work_screen.py×3 | 作業画面に付ける、見た目を一度設定した印 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_view_moved_into` | IDプロパティ | work_screen.py:MOVED_INTO | ui.py, work_screen.py | 作業画面に付ける、最後に物を移した先のコレクション |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_view_moved` | IDプロパティ | work_screen.py:MOVED_COUNT | ui.py, work_screen.py | 作業画面に付ける、最後に移した物の数 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_view_rows` | IDプロパティ | work_screen.py:ROWS_MARK | work_screen.py×3 | 作業画面に付ける、上部の段を一度設定した印 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_view_warning` | IDプロパティ |  | ui.py, work_screen.py | 作業画面に付ける、作ったときの注意の文 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_ws_version` | IDプロパティ |  | work_screen.py | 作業画面のワークスペースの版（古ければ入れ替える） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_zip_tex` | メッシュ属性 |  | zipper_view.py | ジッパーの帯の歯のテクスチャ座標（属性） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Zipper` | マテリアル名 | zipper_view.py:MAT | zipper_view.py×2 | ジッパーのマテリアル |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ZipperPlace` | ノードグループ名 | zipper_view.py:PLACE | zipper_view.py×2 | ジッパーの帯を服の上に置くジオメトリノードのグループ |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_zippers_of` | IDプロパティ |  | zipper_view.py | ジッパーの帯のオブジェクトに付ける、持ち主の服のオブジェクト名 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_Zippers_{…}` | データ名 |  | zipper_view.py | 服ごとのジッパーの帯のオブジェクト。後ろに服の名前 |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_ZipperTeeth` | 画像名 | zipper_view.py:IMG | zipper_view.py×2 | ジッパーの歯の画像（アドオンが描く） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `AC9_{…}` | データ名（名前の頭） |  | button_ui.py, mesh_import.py, properties.py, toolbar.py, undo_guard.py | アドオンが作る物の共通の頭。これで始まる物はピース・体の候補から外す |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |
|  | `ac9_{…}` | IDプロパティ |  | button_view.py | ボタンのスタイル見本に付ける、スタイルの説明の欄（後ろに欄の名前） |  | 0.5.0 以前 | 0.5.0 以前 | 2026-12-01 | 2026-12-01 | 2026-12-01 |

## 同じ値を別々のファイルで定義している所（6 件、新しく増やすと試験が落ちる）

- `AC9_ClothSim_jobs`: blend_record.py, core/old_runs.py
- `AC9_Garment_`: dress.py, garment_mark.py, toolbar.py
- `AC9_Thickness`: dress.py, placed_view.py
- `ac9_collider`: dress.py, toolbar.py
- `ac9_placed`: placed_view.py, toolbar.py
- `ac9_placed_lead`: placed_view.py, selection.py
