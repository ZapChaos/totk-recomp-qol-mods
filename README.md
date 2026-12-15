# TotK Recomp QoL Mods

[简体中文](README.zh-CN.md)

[Horse Companion](#horse-companion) lets you whistle for a distant horse. [Equipment Plus](#equipment-plus) sorts gear by remaining durability and shows a bar on each card. Install either mod or use both together.

<p align="center">
  <img src="https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.2/whistle.gif" alt="Whistle recall on open ground" width="410">
  <img src="https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/pouch.gif" alt="Changing the sort mode in the pouch" width="410">
</p>

Beta targets **Windows x64**, game **1.4.3**, and Recomp **0.5.2** or **0.5.3**.

## Horse Companion

Take a registered horse out of a stable and use the game's normal whistle. A nearby horse runs over as usual. Far away or stuck? The mod looks for a safe place for the horse to reappear. You can also select your horse on the map and choose **Travel** to arrive in the saddle.

[Download Horse Companion 0.2.0-beta.2](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.2/Horse-Companion-0.2.0-beta.2.zip) · [Release notes](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/tag/horse-v0.2.0-beta.2)

One ZIP includes both features. This update fixes a bug where whistling again after a failed recall could just flash the icon. If the game says you can't call your horse there, move to open ground and whistle again. The horse demos were recorded with beta.1.

<details>
<summary>Requesting recall with a second whistle</summary>

![Requesting recall with a second whistle](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.2/rescue.gif)

</details>

<details>
<summary>Map travel straight to the saddle</summary>

![Map travel straight to the saddle](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.2/travel.gif)

</details>

## Equipment Plus

Use the normal sort button to put the gear with the fewest durability points first. Each bar shows the percentage left and turns amber at 20% or less. Weapons, bows and shields each remember their own sort mode. Your choices carry over between the pouch, the quick menu and the item picker you see when opening a chest with a full pouch.

Choose one edition. [Full (recommended)](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Full.zip) · [Sorting-Only](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Sorting-Only.zip) · [Bars-Only](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Bars-Only.zip)

[Equipment Plus release notes](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/tag/equipment-v0.1.0-beta.4)

<details>
<summary>Using the same sort mode in the quick menu</summary>

![Using the same sort mode in the quick menu](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/quick.gif)

</details>

<details>
<summary>Remaining durability bars on equipment cards</summary>

![Remaining durability bars on equipment cards](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/bars.png)

</details>

## Install

1. Back up your saves and exit the game. Use a standard Recomp installation with its build kit. Recomp replaces the executable when it rebuilds, so keep any custom build in a separate installation.
2. Download one player ZIP per mod. Before upgrading, move the entire old mod folder out of `mods`. This applies to every previous Horse Companion edition. Remove any older standalone whistle or travel mods as well.
3. Extract `Horse Companion` or `Equipment Plus` directly into `mods`. Look for `mods/Horse Companion/exefs/subsdk9` or `mods/Equipment Plus/exefs/subsdk9`. If you install both, put each in its own folder.
4. Launch Recomp, wait for the automatic rebuild, and confirm each mod is enabled with its code in the Mods menu. To stop using a mod, disable it and restart, or close Recomp and move its folder outside `mods`.

Avoid combining mods that change the same horse actors, events, sorting behavior, or equipment card layouts. The release pages describe each mod's limits, source archive and SHA-256 checksums.

## Feedback

When reporting a problem, include your game, Recomp and mod versions, other enabled mods and steps to reproduce it. For horse reports, mention the terrain and whether your registered horse was already out of the stable. For equipment reports, mention the edition, menu and item category.

[Report an issue](https://github.com/ZapChaos/totk-recomp-qol-mods/issues/new)

Project code is licensed under [GPL-2.0-only](https://github.com/ZapChaos/totk-recomp-qol-mods/blob/main/LICENSE). This is an unofficial project. Use your own game files and Recomp installation.
