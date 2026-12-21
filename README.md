# Miai Riichi Viewer

![Miai Riichi Viewer analyzing a four-player self-play game in Japanese](docs/miai-riichi-viewer.jpg)

*Miai (ミアイ) refers to a pair of available moves of equal value.*

---

Miai Mahjong is a free and open-source AI for Riichi Mahjong. We trained it from scratch using self-play reinforcement learning.

Use it online at [riichi.miai.moe](https://riichi.miai.moe/) or download the desktop app for Windows and Linux from [GitHub Releases](https://github.com/nanomena/miai-riichi-viewer/releases).

The inference engine and model weights are available in [Mikiri](https://github.com/nanomena/mikiri).

You can paste a game log and select a seat as soon as the desktop window opens. The model list appears when the app is ready to review or play.

Opening Settings checks GitHub for a new release. Choose **Download** to update the app and its built-in models together. **Download updates automatically** also checks at startup. Updates install on exit.

## Open a Mahjong Soul game

Paste a Mahjong Soul replay link into the review form. The desktop app sends the extracted link to [riichi.miai.moe](https://riichi.miai.moe/) and saves the returned game to your local library. If the link identifies a player, the form selects their seat. You can change the seat before starting a review.

The app solves a short challenge on your computer for each new request. Once the site accepts the request, the app saves the receipt locally. If you close the app or lose your connection while waiting, paste the same link again to resume the request. Changing the player in the link starts a separate request.

Opening a link needs an internet connection. You can use a saved game or import an exported game file offline.

## Review and share a position

Use **Marks** to show move probabilities in your hand and **Pick** to show the recommended move in the side panel. Hold the right mouse button over a hidden panel to see just that panel. Hold it over the table to reveal the other hands.

An editor link shares the position with seats labelled A, B, C and D (A, B and C for three players). It leaves out player names and the original review ID. You can return to the original review in the editor window you opened from it. To replace an older link that contains names, open it and copy the new link.

## Import local game logs

In the desktop **Game library**, choose **Bulk import** and select one or more JSON files, each containing one tenhou.net/6 game. This includes Mahjong Soul exports in that format. The library shows how many games it added, skipped as duplicates or could not import. Expand the result to see failed filenames.

Games are listed by the time they were saved to the library. Importing the same game again keeps the first record and its timestamp. Open a game, choose a seat and start a review when ready.

[Build from source](BUILDING.md) · [Licenses and credits](LICENSES.md)
