# AC9の公開手順

公開担当がこの手順と版ごとの台帳を照合する。通常はmainの `publish-distribution.yml` を使い、PR CIで検査した同じZIPを昇格させる。公開時に作り直さない。タグpushの `release.yml` はビルド/検査だけで、Releaseへ添付しない。

## 1. 最終レビュー前に形を揃える

対象機能、日英説明書、公開範囲JSON、AC9の単一ZIPを揃える。NeDOはNeDOの配布元から別に導入する。旧配布への承認を新形式に引き継がない。

版を上げるコミットで、`ac9_cloth_sim/blender_manifest.toml` と `.github/release_scope.json` の版を揃え、`asset_publication_approved` と `ready` を両方falseへ戻す。release-scope CIはPRの各コミットを検査し、後続コミットで戻しても版上げ時の戻し忘れを拒否する。最終的な公開許可は後続の同じ版のコミットで記録し、最終headへのレビューを受ける。squash後のmainには許可済みの最終状態が入るため、コミットごとの戻し忘れ検査は合流前のPR履歴に対して行う。

README日英・説明書の日英トップ/導入頁・CHANGELOGは、同じ候補に公開後の文面を用意する。導入ページは恒久URLを使い、「公開準備中」の切替用PRを後から必要とする形にしない。`check_installation_entry.py` をsourceと生成HTMLへ実行する。本文はルートの `CHANGELOG.md` の対象版の節から取り、日付・変更点・α版の明記を必須とする。Unreleasedや準備中の節は公開前に拒否する。

積み重ねたPRは、先行PRを合流して後続のbaseをmainへ変更し、競合を解消する。**base/headが確定してから最終Approveを依頼する。** 後でbaseやcommitを変更すると、内容が同じでも再Approveが必要になることがある。候補README・説明書候補の閲覧方法・配布物・未完をレビュー依頼へ添える。OSS範囲の承認を機能全体の保証として扱わない。

内部PR/mainのrelease-scope CIで、公開処理の回帰とActions tokenによる権限APIの読取りを確認する。fork PRはそのAPI検査を除いて回帰を通す。担当者のIDと実権限はログでも確認する。`--check-access` は認証情報を出さず、公開操作もしない。

## 2. 同じ成果物で導入を検査する

成功した同一repoのrelease PR CIのrun IDと、最終head SHAを固定する。artifact保持は5日なので、その期限内にレビュー・合流・タグ・事前検査・公開を終える。`extension-zip` artifactのZIP、Blender目録、build.jsonを揃える。ZIPのCRC、サイズ、SHA-256、ID、版、対応OSと、wheelやソルバーバイナリの不在を確認する。別runで再生成したZIPは、同名でも別の成果物として扱う。

同じAC9 ZIPで初回導入、旧版からの更新、AC9単体でのパターン編集と、NeDOを別途導入したシミュレーションを検査する。Windowsでは短い専用の隔離プロファイルを使い、ユーザーの設定を試験台にしない。長い検査パスでの失敗は保存し、未使用の短いプロファイルで確認し直す。導入検査と布の品質検査は分ける。

manifest/JSONはUTF-8で読み書きし、子の配布元生成には `sys.executable` を使う。WindowsのUTF-8モード無効時にも日本語入りデータを通して検査する。

## 3. 最終承認・合流・タグ

maintainerが `asset_publication_approved=true` とし、公開後の `production_install_update_check` だけを残した最終候補についてCI/Approveを得て、通常の保護ルールに従いsquashマージする。**許可のコミットはレビュー依頼の直前に積み、Approveの依頼は許可を含む最終headへの1回だけにする。** 許可の前にレビューを頼むと、許可のコミットで再Approveが必要になる。`ready` は本番導入確認までfalseを維持する。設定だけで公開は実行されない。push・PR作成/変更/閉鎖・マージ・公開設定変更は、今回の本人指示に従い各実行前に確認する。

承認は各人の最新の有効状態を使い、対象SHAへのApproveと、そのユーザーIDに一致する**リポジトリのwrite/admin権限**をAPIで照合する。maintainはこのAPI上writeへ対応する。`author_association` は認証環境で見え方が変わるため許可条件に使わない。非権限者・古いSHA・失効承認、API障害・ID不一致には許可を与えない。[GitHubの権限API](https://docs.github.com/en/rest/collaborators/collaborators#get-repository-permissions-for-a-user)

既存権限の担当者が `v<本体版>` を現在mainへ用意する。旧形式から切り替えるときは新しい版を使う。公開済みのタグ、ZIP、台帳を保持する。公開workflow自身はタグを作らない。

## 4. Actionsで事前検査し、同じ入力で公開する

mainのpublish-distributionを **mode=preflight** で実行し、固定した `tested_run_id` / `source_sha` を渡す。これが既定モード。Release作成/upload/edit、remote push、docs dispatchを行わない。成功のpreflight.jsonと、失敗のfailure.jsonを `publication-preflight` artifactへ残す。外部コマンド失敗時は終了コードとstderrを示す（環境変数のtoken/password/secret値は伏せる）。取得・検査用のローカル作業領域は作成する。事前検査の待ち行列はrun IDごとに分け、本番公開・配信の待機枠を置き換えない。

この事前検査は合流・タグpush後にしか通せない。タグ後にmainへのコミットが必要な失敗が出たら、タグを動かさず次のパッチ版（0.6.0なら0.6.1）へ上げる。Actions公開の通し成功はまだ未検証。Actionsで止まった場合は、同じ承認済みツール・固定入力を既存maintainer認証で手元実行する経路を代替とするが、本人確認を取ってから行う。

事前検査と公開実行は同じ関門を通る。

1. 同じrepoの成功したrelease PR CIとsource、mainへ合流済みのPR、同headの有効な権限者の承認。
2. source treeと現在mainの完全一致、検査済みZIP・目録・scopeの整合、本体タグのmain一致。
3. 既存catalogの保持台帳、版の後退とURL/SHA上書きの拒否、本体のリリースノートの準備。
4. 既存Release/assetの重複・サイズ/digestと、認証付き再取得によるbytes照合。

読取でdraftが見えないことは、draft不存在や書込み権限の証明ではない。preflightの成功を後日の許可証にせず、実行時にも全条件を再確認する。

成功後、**同じrun ID/source SHAでmode=publish** を実行する。AC9のZIPをdraftへ置いて再取得照合し、本体を通常ReleaseかつLatest=trueとして公開する。本体の題は `AC9 Cloth Sim <版>`、本文はCHANGELOGの対象節を使う。`releases/latest` のタグ、公開状態、題名と本文を検査し、一致すれば匿名で再取得してCIのZIPとサイズ・SHA-256を比較する。[GitHub CLIのRelease属性](https://cli.github.com/manual/gh_release_edit)

## 5. 目録・サイト・本番導入

検証済み参照から目録を生成し `distribution-catalog` ブランチへ記録して、mainのdocsを明示実行する。mainへ直接pushしない。GITHUB_TOKENのpushによる別workflowの自動起動には依存しない。[イベントの説明](https://docs.github.com/en/actions/concepts/security/github_token)

docsは固定catalogをサイトへ取り込み、他系統・静的ファイルを保持する。mainのdocsと公開処理は同じpages concurrency、PRは番号ごとの別groupを使う。配信直前にmain/catalog先端・保持台帳・匿名で取得した公開ZIPのbytesを照合する。未作成catalog・取得失敗・古い世代は旧サイトを保持して停止する。初回のcatalog待ちは、asset/catalog準備後のdocs再実行が再開点。

本番HTTPSのページ・目録・AC9 ZIP、Blenderでの初回導入/本体再導入/旧版からの更新を検査し、URL/SHA/版と結果を残す。ローカル候補URLの結果を流用しない。完了後の状態表示同期は通常レビューで行い、公開済みタグ/ZIPは変えない。

「公開した」と報告する前に、次の5項目を本番で照合する。実装済み・本番確認済み・未確認を分け、1〜3の画面を報告へ貼る。HTTP200やZIP導入だけを、この完成条件の代わりにしない。

1. ログアウト状態のGitHubトップ日英に準備中表記がなく、正式導入ページへ進める。
2. 本体が通常Release・Latestで、本文に変更点とα版の明記があり、`releases/latest` が今回の本体タグを返す。
3. 導入ページが今回の版を示し、ドラッグリンクが本番の目録を指定している。
4. 説明書の日英トップ・インストール頁から導入ページへ進める。docs CIは生成HTMLと目録、導入ページの見出し版を検査する。mainの配信ではmanifestとも照合してからartifactを作り、配信直前のmain/catalog世代検査で同じ組を保証する。合流直後に旧版catalogしかなければ旧サイトを維持し、新asset/catalog公開後の再実行を待つ。配信後も本番ページ・目録・見出し版を照合する。失敗しても配信済み状態が自動で戻るわけではないため、成功扱いせず停止箇所を残す。
5. 隔離Blenderで、本番リンクURLから初回導入・前版からの更新を確認する。物理的なブラウザ→Blenderのドラッグは本人が行う（11/30決定）。AIが空の隔離Blenderと本番リンクを用意し、本人確認を待つ。HTML/index検査をこの操作の確認済み扱いにしない。

## 6. 停止からの再開

- 失敗箇所と外部に何を作成/公開したかを確認する。承認照合で止まっても、再Approve依頼の前に同headの承認が残っているか調べる。
- Release公開後、目録やサイトの更新前に止まる場合がある。Latest不一致でも公開済みassetは消さず、原因と現状態を記録し、同じ入力での安全な再開か次の版への修正を選ぶ。
- 新規draft作成成功後は同じタグの読取だけを最大7回・待機合計61秒まで行う。見えなければupload前に明示エラーで止まる。API失敗や重複を「未作成」として救済しない。
- 同じrun/sourceを新しい作業領域で再実行して全関門を再確認する。既存assetは再取得し同SHAなら再利用する。異なるbytesの上書き、`--clobber`、force、タグ移動はしない。[上書き動作](https://cli.github.com/manual/gh_release_upload)
- 公開後の目録/サイトだけの失敗も同じ入力から再開する。同じ来歴の再試行ではcatalog_parentだけを変える不要なcommitを作らない。main/catalogが進んだ場合やartifact失効時は、古いジョブを無理に通さず対象と成果物を確認し直す。
- 認証や公開ツールの不具合に対して許可条件を緩めない。コード修正は通常レビューへ戻す。例外的に既存maintainer認証で**同じ承認済みツール**を使う場合は、経路・権限・ログ保存先を示して本人の許可を得る。秘密情報をコピー/出力せず、並行公開/配信がないことを確認し、全関門・固定入力を保って記録と結果を共有する。
