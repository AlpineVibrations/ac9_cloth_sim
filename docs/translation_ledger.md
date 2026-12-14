# 翻訳の台帳（自動で作る）

`tests/test_i18n_coverage.py` を回すたびに作り直す表。日本語の訳がまだ無い英語の一覧（全部の文は `ui_text_catalog.md`）。
機能を master に入れるときに、その機能の行を訳す。訳が無くても取り込みは止めない（ボタンの名前だけは試験が止める）。

- 訳し終えた行（`i18n_ja.py` に入った英語）は次に回したときに消える。消えた行の記録は git の履歴に残る。
- 「訳し直し」は、英語が書き換えられて前の訳が使われなくなった行。前の英語と前の訳を「前の訳」に出す。
- 「メモ」の欄は人が書いてよい（どの機能で足したか、用語集のどれに合わせるか）。作り直しても残す。
- 公開前の関門（配布の検査）は、この表が空でないと不合格にする。


未訳 40 件・訳し直し 6 件

| 状態 | 英語 | 日本語 | 見つけた日 | 場所 | 前の訳 | メモ |
|---|---|---|---|---|---|---|
| 未訳 | AC9 requires NeDO {0}. Replace the enabled NeDO {1} with the {0} ZIP in Blender Preferences. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | Blender could not load NeDO Neural Physics. Reinstall the NeDO {0} ZIP for your platform and enable it in Preferences > Add-ons. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | Enable NeDO Neural Physics in Blender Preferences > Add-ons. Turn off Enabled Only to find it. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | Enable the NeDO repository in Blender Preferences > Get Extensions > Repositories, then enable NeDO Neural Physics in Add-ons. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | Install the NeDO Neural Physics {0} ZIP from Preferences > Get Extensions > Install from Disk, then enable NeDO in Add-ons. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | Invalid NeDO pin vertex. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | Invalid NeDO seam IDs. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | Invalid density or stiffness in the simulation fabric. |  | 2026-12-13 | core/fabric.py |  |  |
| 未訳 | More than one NeDO Neural Physics extension is enabled. Keep one enabled in Blender Preferences > Add-ons. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | NeDO cannot run {0} with these controls yet: {1}. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | NeDO could not close the seam between {0} and {1} in {2} ({3} mm open). |  | 2026-12-13 | nedo.py |  |  |
| 訳し直し | NeDO needs a finite frame count for {0}. |  | 2026-12-13 | nedo.py | Simulation frames could not be read: {0} → シミュレーションのフレームを読めませんでした: {0} |  |
| 未訳 | NeDO needs seam IDs for this sewing plan. |  | 2026-12-13 | nedo.py |  |  |
| 訳し直し | NeDO produced an invalid simulation frame. |  | 2026-12-13 | nedo.py | Saved simulation state resumed → 保存したシミュレーションの状態から再開しました |  |
| 未訳 | NeDO's compute backend is unavailable. Reinstall the NeDO {0} ZIP for your platform or use the NumPy ZIP. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | NeDO's installation is incomplete. Reinstall the NeDO {0} ZIP and enable it in Blender Preferences > Add-ons. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | NeDO's manifest has no version. Reinstall the NeDO {0} ZIP. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | NeDO's packaged weights are missing or invalid. Reinstall the NeDO {0} ZIP. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | NeDO's solver API could not be loaded. Reinstall the NeDO {0} ZIP for your platform and restart Blender. |  | 2026-12-13 | nedo.py |  |  |
| 訳し直し | NeDO: stage {0}/{1}, frame {2}/{3} |  | 2026-12-13 | dress.py | stage {0}/{1}: {2} → 段 {0}/{1}: {2} |  |
| 訳し直し | Sew and drape the placed pattern pieces with NeDO. Press Esc to stop. |  | 2026-12-13 | AC9_OT_SimDress | Sew and dress: mesh the pattern, lay the placed pieces round the avatar and run the Newton solver (Esc to stop) → 縫い合わせて着せます。型紙をメッシュにし、配置したピースをアバターのまわりに置いて Newton の計算を実行します（Esc で停止） |  |
| 未訳 | Switch to Object Mode to simulate. |  | 2026-12-13 | dress.py |  |  |
| 未訳 | The NeDO start contains a collapsed cloth triangle. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | The NeDO start contains invalid coordinates or no triangles. |  | 2026-12-13 | nedo.py |  |  |
| 未訳 | The NeDO start contains invalid coordinates. |  | 2026-12-13 | nedo.py |  |  |
| 訳し直し | The garment changed during simulation. Start the simulation again. |  | 2026-12-13 | dress.py | Newton preload ended during startup; try Sim again → 開始中にNewtonの先読みが終了しました。もう一度Simを開始してください |  |
| 訳し直し | There are no active pieces in the NeDO sewing plan. |  | 2026-12-13 | nedo.py | Garment frozen until the piece is sewn on → ピースが縫い付くまで服をフリーズしています |  |
| 未訳 | Change seams that use Ease before starting Live. |  | 2026-12-14 | nedo_live.py |  |  |
| 未訳 | Invalid NeDO elastic on {0}. |  | 2026-12-14 | nedo.py |  |  |
| 未訳 | Invalid NeDO tack or fastener vertices. |  | 2026-12-14 | nedo.py |  |  |
| 未訳 | Live frame {0}. Ctrl-drag to grab. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | Live needs a Blender window. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | Local Sim needs the displayed garment's mesh layout. Use Phase Sim after changing the pattern or Particle Distance. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | Local Sim: frame {0}. Stop or Esc keeps the last shape. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | NeDO cannot enable a seam fold or a shaped seam path during Live. |  | 2026-12-14 | nedo_live.py |  |  |
| 未訳 | NeDO cannot maintain mirror symmetry during simulation. Use mirrored placement. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | NeDO could not resolve an elastic: {0}. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | NeDO does not support body tape attachment {0}. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | NeDO found no cloth hinges for fold {0}. |  | 2026-12-14 | nedo.py |  |  |
| 未訳 | NeDO found no cloth triangles for elastic on {0}. |  | 2026-12-14 | nedo.py |  |  |
| 未訳 | NeDO needs a valid line for elastic or ease. |  | 2026-12-14 | nedo.py |  |  |
| 未訳 | Show the adjusted shape of {0} before running Local Sim. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | The pattern changed during simulation. Start the simulation again. |  | 2026-12-14 | nedo_live.py |  |  |
| 未訳 | This line needs a new simulation to change its fold |  | 2026-12-14 | draft_tool.py |  |  |
| 未訳 | Use Phase Sim to sew the adjusted pieces back before running Local Sim. |  | 2026-12-14 | dress.py |  |  |
| 未訳 | Use gravity for the next Local Sim |  | 2026-12-14 | properties.py |  |  |
