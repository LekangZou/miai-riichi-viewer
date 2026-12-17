---
title: Understand Miai
updated: 2026-12-16
---

The current version of Miai is trained from scratch with zero human gameplay, entirely by self-play reinforcement learning, using a similar recipe to our [other bots](https://miai.moe/arcade). Miai is strong in terms of average performance. Our published version achieves around +7.4 pt (+2.3 dan) against our replication of Mortal under the Tenhou 7-dan rating. As it is widely believed that Mortal can hold a stable 8-dan rating on Tenhou, this suggests our bot might hold a stable 10-dan rating by estimation.

```evaluation
mortal
```

```evaluation
epsilon
```

## Miai A, B, and C

The current version of Miai supports three main models: Miai A (chase-first), Miai B (balanced) and Miai C (avoid-fourth). The avoid-fourth model aims to maximize its expected pt in the Tenhou Houou room at 7-dan. The chase-first model appears to be a flipped version of the avoid-fourth model, with a higher reward for 1st place compared to the M-League assignment. The balanced one follows a reward pattern similar to the Majsoul Throne Room assignment.

It turns out each model performs best with its designed assignment.

```styles
```

## Miai H

As Nash equilibria have equivalent values only in two-player zero-sum games, the optimal policy in Mahjong depends on the player pool. Miai H is an experimental model fine-tuned on human gameplay data to best respond to human players. This enables further advantages against human-like opponents, such as Mortal.

```evaluation
miai-h-mortal
```

## Agreement and blunder rate

The agreement with Miai measures how likely Miai is to take the action played in each decision, relative to its own first choice, while the blunder rate is the share of decisions where Miai would choose the played action with less than 1% probability. According to our analysis, the agreement with Miai has some correlation with the strength of the player.

```houou
```

However, moves that differ from Miai's choice can lose very different amounts, depending on the situation. The estimated pt loss measures the counterfactual loss of taking such a move in the current situation, with Miai playing the rest of the game, in the pt of the corresponding end-of-game assignment.

```loss
The same players and games as above, against each player's estimated average loss as their reviews' summaries give it, averaged over their 50 games. One regular, at 73.4% agreement, is off the chart; the shading is Tokujou players ±1σ, estimated.
```

## More Q & A

### Is Miai free to use?

Yes! Miai is part of my academic research and is built for research purposes. Anyone is welcome to use it to review and study their games at no cost.

### How is Miai trained?

Miai is trained in a similar way to our [other bots](https://miai.moe/arcade). I expect to share more details on the training recipe soon.

### Will Miai be open source?

I expect so, and fairly soon. The recent release of [Epsilon](https://github.com/KoutaChan/Epsilon), an open-source Mahjong bot, suggests the community is more open to strong public bots than it once was. Chess and Go show what can follow: open engines deepened everyone's understanding of the game and made room for many tools built on top of them. I hope Mahjong goes the same way.

### Which style should I pick?

Although each style is trained with its intended reward, avoid-fourth is not always the best choice, even in online riichi Mahjong, where scoring is generally oriented toward avoiding fourth place. This is because playstyles matter: more aggressive play can sometimes exploit other players.

### If Miai disagrees with my move, was my move wrong?

Not necessarily. Remarkably, Mahjong has counter loops, in which different styles of play can each beat another. So while Miai is strong on average, it does not necessarily make the best decision against every opponent. Miai can also simply make mistakes, as any neural network can.

### I am sure Miai is making a mistake in this situation. What can I do?

You can [open an issue](https://github.com/nanomena/miai-riichi-viewer/issues) with the position and the move you expected. Remove private player details before sharing a game record.

### How can I report a bug?

[Open an issue](https://github.com/nanomena/miai-riichi-viewer/issues) with the steps to reproduce it and the version of Miai Riichi Viewer you used.

```logo
```
