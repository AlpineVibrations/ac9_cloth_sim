# AC9 Cloth Sim

[English](README.md)

Blender の中で、2D の型紙と 3D の服を行き来しながら服を作るアドオンです。
型紙を描いて縫い合わせ、アバターに着せて、物理シミュレーションでシルエットやドレープを確かめます。
手持ちの型紙（BOM.xml・DXF）や、UV シーム付きのメッシュから始めることもできます。

**[説明書（日本語）](https://openfashion-labs.github.io/ac9_cloth_sim/ja/) · [User guide (English)](https://openfashion-labs.github.io/ac9_cloth_sim/)**

## 動作環境・開発状況

NeDO 対応版の対象は Blender 5.2.0 以降の Apple Silicon、Windows x64、Linux x64 です。布の計算には NeDO Neural Physics 1.6.2 を別に入れます。
確認結果は[リリース検証表](docs/nedo_solver.md#release-verification)を参照してください。

現在はα版です。機能・操作は今後変わります。保存した.blendが次の版で開けない場合があります。

## インストール

**[インストールの手順（説明書）](https://openfashion-labs.github.io/ac9_cloth_sim/ja/installation/)** — NeDO 対応版では、Blender のプリファレンスから AC9 と NeDO の ZIP を 1 つずつ入れます。

## 困ったとき

使い方とトラブル対処は説明書へ。不具合は[Issues](https://github.com/openfashion-labs/ac9_cloth_sim/issues)へご報告ください。

## ライセンス

アドオン本体は無料で、商用にも使えます。[GPL-3.0-or-later](LICENSE)。Copyright (C) 2026 OpenFashion。
第三者部品はそれぞれの条件に従います。[THIRD_PARTY_NOTICES.txt](ac9_cloth_sim/THIRD_PARTY_NOTICES.txt)をご覧ください。
付属アバターは[CC0 1.0](ac9_cloth_sim/avatar_LICENSE.txt)です。
