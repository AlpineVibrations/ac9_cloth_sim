---
title: Before you start
sidebar_position: 2.5
---

# Before you start

After installation, check these few preparations and continue to [Your first garment](first-garment.md). You do not need to learn every setting first. Asking an AI is optional: skip it now and return when you need help.

## Ask an AI about using the add-on {#ask-ai}

1. Copy **LLM/README.md** from the **installed add-on**. Use the documentation that came with the same version.
2. Attach it to your AI. For button-by-button instructions, also attach `procedures.md` from the same folder.
3. Include the add-on version, what you want to do, and the current screen state.

<details>
<summary>Where to find the files and what to check before sharing</summary>

The documentation is installed with the main add-on. You do not need to keep the downloaded ZIP or its extracted folder. For example, the default Windows user extension repository for Blender 5.2 may contain it here:

```text
%APPDATA%\Blender Foundation\Blender\5.2\extensions\user_default\ac9_cloth_sim\LLM
```

Paste the folder path into File Explorer's address bar. Copy the documents to your own working folder; do not move or edit the installed files. This is an example: Blender versions, repository names and custom locations differ. If missing, check the repository path in Blender's **Preferences > Get Extensions**. Look inside the `ac9_cloth_sim` extension.

For example, ask: “Using this version's guide, how should I save my work if I only need the final garment shape?” This does not imply an AI service is built in, data is sent automatically, or your AI is authorized to operate Blender. Check its instructions against your version's screen.

</details>

## Save a separate copy {#save-first}

**Save the .blend file**. When using a supplied example, save a separate copy to keep the original. Choose the folder where you want to keep your project.

If you only need the final garment shape, continue with the defaults. Only if you want to replay the movement later, turn **Keep Simulate Frames on before starting**. The defaults are fine for now; see [where to change it](preferences.md#keep-frames) when you need recorded movement.

## Your first simulation {#settings}

- Enable [NeDO 1.6.2](install.md#runtime-install) before the first simulation.
- <a id="first-run"></a>The first run may need preparation time. Watch the status and wait instead of repeatedly pressing the button.
- <a id="f5-starts-and-stops-space-keeps-blenders-action"></a>In the AC9 Work Screen, **Alt+Space** starts and stops Simulate by default. **Space** keeps Blender's action, such as playback.

If you are new to the screen controls, read [Blender basics](blender-basics.md) first, then [Your first garment](first-garment.md). Experienced users can go straight to the garment tutorial.

For the purpose of each setting and when to change it, use the optional [Add-on settings reference](preferences.md).


## More about saving and settings

| Question | Reference |
|---|---|
| <a id="shape-and-frames"></a>Final shape or recorded frames? | [What remains](saving.md#shape-and-frames) |
| <a id="storage"></a>Where is data saved? | [Storage locations](saving.md#storage) |
| <a id="cache"></a>Delete frames or old runs? | [What deletion changes](saving.md#cache) |
| <a id="before-moving"></a>Before deleting or moving? | [Checks before moving](saving.md#before-moving) |
| <a id="backup"></a>Another PC or a backup? | [What to copy](saving.md#backup) |
