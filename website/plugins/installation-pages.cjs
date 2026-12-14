// Generated before either docs plugin loads; no catalog fetch runs in the browser.
const fs = require('node:fs');
const path = require('node:path');
const BASE = 'https://openfashion-labs.github.io/ac9_cloth_sim/';
const INDEX = BASE + 'extensions/preview/index.json';
const NEDO = 'https://github.com/Ni-zav/nedo-blender/releases/tag/v1.6.2';
const PLATFORMS = ['linux-x64', 'macos-arm64', 'windows-x64'];
const escape = value => String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

function generateInstallationPages(root) {
  const file = path.join(root, 'website/static/extensions/preview/index.json');
  if (!fs.existsSync(file)) throw new Error('Installation catalog missing: run catalog_site.py overlay before building the site');
  const index = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (index.version !== 'v1' || !Array.isArray(index.data)) throw new Error('Invalid installation catalog');
  const rows = new Map(index.data.map(row => [row.id, row]));
  const main = rows.get('ac9_cloth_sim');
  const runtime = rows.get('ac9_cloth_sim_runtime');
  // Keep generating pages for the retained catalog until publication replaces it.
  const legacy = index.data.length === 2 && main && runtime;
  if (!legacy && (index.data.length !== 1 || !main)) throw new Error('Expected one AC9 extension in the installation catalog');
  for (const row of legacy ? [main, runtime] : [main]) {
    if (!row || !/^\d+\.\d+\.\d+$/.test(row.version) || !row.platforms?.includes('windows-x64')) throw new Error('Missing package/version/platform in installation catalog');
    const url = new URL(row.archive_url);
    if (url.origin !== 'https://github.com' || !url.pathname.startsWith('/openfashion-labs/ac9_cloth_sim/releases/download/') || url.search || url.hash || !url.pathname.endsWith('.zip')) throw new Error('Invalid installation archive URL');
  }
  if (!legacy && ([...main.platforms].sort().join(',') !== PLATFORMS.join(',')
      || main.blender_version_min !== '5.2.0' || main.python_versions?.length
      || main.archive_url !== `https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/v${main.version}/ac9_cloth_sim-${main.version}.zip`)) {
    throw new Error('Invalid cross-platform AC9 archive');
  }
  const drag = row => {
    const url = new URL(row.archive_url);
    url.searchParams.set('repository', INDEX);
    url.searchParams.set('platforms', row.platforms.join(','));
    if (row.blender_version_min) url.searchParams.set('blender_version_min', row.blender_version_min);
    if (row.blender_version_max) url.searchParams.set('blender_version_max', row.blender_version_max);
    if (row.python_versions) url.searchParams.set('python_versions', row.python_versions.join(','));
    return escape(url.href);
  };
  const full = `https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/v${main.version}/ac9_cloth_sim-${main.version}-full.zip`;
  const button = (row, label) => `<a class="button button--primary margin-bottom--md install-drag" draggable="true" href="${drag(row)}">${escape(label)}</a>`;
  const content = legacy ? {
    ja: `Blender 5.2・Windows x64向けです。初回は本体と物理エンジンの両方が必要です。

## 本体を入れる

${button(main, '本体をBlenderへドラッグ')}

[インストール手順](install.md#extensions-install)に沿って、上のボタンをBlenderへドラッグします。

## 物理エンジンを入れる

本体の導入後、[アドオン設定の「物理エンジンを入れる」](install.md#runtime-install)を押して、NewtonとWarpを導入してください。

## ZIPから入れる場合

[全部入りZIPをダウンロード](${full})。既存環境から自動で切り替わる方式ではありません。[ZIPからの導入手順](install.md)を確認してください。

導入後は「[使い始める前に](before-start.md)」へ進みます。`,
    en: `For Blender 5.2 on Windows x64. A first installation needs both the main add-on and the physics engine.

## Install the main add-on

${button(main, 'Drag the main add-on into Blender')}

Drag the button above into Blender, following the [installation steps](install.md#extensions-install).

## Install the physics engine

After installing the main add-on, use [Install Runtime in its preferences](install.md#runtime-install) to install Newton and Warp.

## Install from a ZIP instead

[Download the all-in-one ZIP](${full}). This does not automatically migrate an existing installation. See the [manual ZIP installation steps](install.md).

After installation, continue to [Before you start](before-start.md).`,
  } : {
    ja: `Blender 5.2以降の macOS (Apple Silicon)、Windows x64、Linux x64 に対応します。

${button(main, '本体をBlenderへドラッグ')}

[AC9のZIPをダウンロード](${main.archive_url})して、Blenderの **プリファレンス → エクステンションを入手 → ディスクからインストール** から導入することもできます。

布をシミュレーションするには、環境に合った [NeDO Neural Physics 1.6.2](${NEDO}) のZIPを別にインストールして有効にします。パターン編集と配置はAC9だけで使えます。

導入後は「[使い始める前に](before-start.md)」へ進みます。`,
    en: `For Blender 5.2 and later on macOS (Apple Silicon), Windows x64, and Linux x64.

${button(main, 'Drag the main add-on into Blender')}

You can also [download the AC9 ZIP](${main.archive_url}) and install it from **Preferences → Get Extensions → Install from Disk**.

For cloth simulation, separately install and enable the [NeDO Neural Physics 1.6.2](${NEDO}) ZIP for your platform. You can draft and place patterns with AC9 alone.

After installation, continue to [Before you start](before-start.md).`,
  };
  for (const lang of ['ja', 'en']) {
    const target = path.join(root, 'docs', lang, 'installation.md');
    const label = lang === 'ja' ? 'インストール用リンク' : 'Installation links';
    const text = `---\ntitle: ${label}\nsidebar_label: ${label}\nsidebar_position: 2.2\n---\n\n# AC9 Cloth Sim ${main.version}\n\n${content[lang]}\n`;
    fs.writeFileSync(target, text, 'utf8');
  }
  return {version: main.version};
}
module.exports = {generateInstallationPages};
