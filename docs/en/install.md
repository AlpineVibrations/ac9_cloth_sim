---
title: Installation and Requirements 🎦
sidebar_position: 2
---

# Installation and Requirements 🎦

## Requirements

- Blender **5.2.0 or later**. The AC9 ZIP targets macOS on Apple Silicon (ARM64), Windows x64, and Linux x64.
- Install **AC9 Cloth Sim** for drafting, importing, editing, placement, and Band on Edge.
- Install **NeDO Neural Physics 1.6.2** separately for Simulate, Phase Sim, Local Sim, and Live. The native backend uses the CPU. The NumPy ZIP also works without NVIDIA hardware, drivers, or CUDA.
- The local AC9 ZIP passed Simulate, editable result, and Live checks on Apple Silicon with Blender 5.3.0 and both NeDO backends. Checks for Windows x64, Linux x64, and the declared Blender 5.2.0 minimum are pending.
- This is alpha software. Keep a backup of your .blend and its matching result folder before updating.

## Install AC9 {#extensions-install}

Use [Installation links](installation.md) to find the available public build. For the NeDO workflow, use a release or test build with the single `ac9_cloth_sim-<version>.zip`. Public pages for earlier versions may still show the earlier physics engine.

1. Leave the ZIP compressed. In Blender, open **Edit → Preferences → Get Extensions**.
2. Open the menu at the upper right, choose **Install from Disk…**, and select the AC9 ZIP.
3. In **Preferences → Add-ons**, make sure **AC9 Cloth Sim** is enabled. In the 3D viewport, press **N** and look for the **AC9 Cloth Sim** tab.
4. If you installed through a repository, check **Get Extensions** for AC9 updates. For a manual installation, install the new ZIP yourself. Restart Blender after updating.

## Install NeDO for simulation {#runtime-install}

<a id="runtime"></a>
<a id="requirements-for-the-calculation"></a>

1. Download the ZIP for your platform from [NeDO Neural Physics 1.6.2](https://github.com/Ni-zav/nedo-blender/releases/tag/v1.6.2). If the native backend fails to load or you want the CPU fallback, choose the **NumPy ZIP** (`nedo_sim-1.6.2-numpy.zip`).
2. Choose **Preferences → Get Extensions → Install from Disk…** again and select the NeDO ZIP.
3. In **Preferences → Add-ons**, turn off **Enabled Only** if needed and enable **NeDO Neural Physics**. Keep one enabled copy in Blender. Check that its extension repository is enabled too.
4. Return to AC9 and use **Simulate** on a placed pattern. For a warning about the installed version, weights, or backend, see [Troubleshooting](troubleshooting.md#simulation).

## Uninstall {#uninstall}

Stop any run and save your project. Remove AC9 through **Preferences → Get Extensions**. If you also want to remove NeDO, remove its separate entry there. Use [Saving, frames and backups](saving.md#cache) to manage the files next to a project.

<a id="what-to-do-first"></a>

## First preparations

Continue to [Before you start](before-start.md). Use an upright avatar facing −Y. Choose Japanese under **Preferences → Interface → Translation → Language** for the Japanese interface.
