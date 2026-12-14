---
title: Add-on settings reference
sidebar_position: 6.5
---

# Add-on settings reference

Use this page to look up a setting or change it for your workflow. First-time users can follow [Before you start](before-start.md) without changing everything here.

Open **Edit > Preferences > Add-ons > AC9 Cloth Sim**. These are mainly settings of the add-on **on this computer**. Garment-specific fabrics and seams are edited in the Work Screen.

## Regular settings

The rows follow the screen order. Defaults refer to a fresh installation; settings you changed previously may differ.

| Setting | Purpose | Default and when to change it |
|---|---|---|
| <a id="default-unit"></a>**Units** | Chooses the initial display unit for a new garment | **mm**. Change it to work in cm or another unit; the Setup unit buttons also update this preference. A scene with units already set is not overwritten |
| <a id="keep-frames"></a>**Keep Simulate Frames** | Keeps intermediate shapes from start to stop for timeline playback | **Off** keeps the final shape only. Turn it on before starting to replay movement later. Longer runs use more disk space. This setting belongs to this computer, not to each file |
| <a id="keep-old-runs"></a>**Keep Old Runs** | Keeps earlier result folders of the same garment | **Off** cleans older results while keeping the latest for each garment. Enable to compare runs. This is separate from keeping intermediate frames of the current run |
| <a id="show-hints"></a>**Show Hints** | Shows short how-to lines in panels | **On**. Turn it off once familiar with the controls if you prefer less text |
| <a id="cursor-notes"></a>**Show Refusals by the Cursor** | Shows the reason near the cursor when an action in a view cannot be performed | **On**. Turn it off if distracting; the status-bar message remains |
| <a id="experimental"></a>**Experimental Features** | Shows features still being tried and diagnostic settings | **Off**. Leave it off for the regular tutorial. Enable only when trying those features, following their [specific instructions](features/roles.md) |

Keep Simulate Frames also appears under **AC9 Run > Settings** in the Properties editor. **Both places change the same value.**

## Hotkeys {#hotkeys}

By default, **Alt+Space** starts and stops Simulate in the AC9 Work Screen. Change the assigned key under Hotkeys, or clear its checkbox to disable the assignment. Outside the AC9 Work Screen this key does not start simulation. Space keeps Blender's action.

## Simulation engine {#runtime}

Install the separate [NeDO extension](install.md#runtime-install) in Blender.

## Additional items with Experimental Features enabled {#timing}

| Setting or action | Purpose and default |
|---|---|
| <a id="latency-recording"></a>**Record UI Timing** | **Off**. Records local operation timing to investigate slow responses. There is no automatic upload. Logs older than seven days are deleted |
| <a id="open-timing-logs"></a>**Open Timing Logs** | Opens the timing-log folder. It is not needed for ordinary garment work |

## Recorded frames and calculation preparation

See [Saving, frames and backups](saving.md) for storage locations and the effects of deleting data.
