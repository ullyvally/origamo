# Existing-player new-game confirmation

After `FUN_10af_0e7c` returns, `FUN_10af_1446` compares the old selected-player
index saved in DS:`01f2` with current DS:`087e`. If they are equal, it displays
`Do you want to start a new game?` (`0450 + 046f = DS:08bf`). This condition
means the recovered confirmation is specifically reached when name selection
left the selected index unchanged, such as choosing an existing player. A newly
created player changes the index and bypasses this particular prompt.

| input | branch | effects | confidence |
|---|---|---|---|
| `Y` (`59h`) or `y` (`79h`) | Yes | sets DS:`9b78=1`; calls `FUN_1723_01a4`; calls `FUN_1723_0366(1)` to replace initialized mode-state tables; displays DS:`08e0`, `Player data has been cleared` | confirmed |
| `N` (`4eh`) or `n` (`6eh`) | No | performs none of the Yes-only reset calls; reloads menu buttons with `FUN_10af_0440` and continues the enclosing menu loop | confirmed |
| other input | wait | loop continues until one of the four codes | confirmed |

This code establishes the previously unknown post-No state: it returns to the
same interactive front-end loop, and no new game is started. Runtime evidence
independently confirms the latter result.

Record creation and this existing-player reset are distinct confirmations. The
precise next gameplay state after Yes is controlled by the later PLAY/front-end
flow; it is not initialized directly by this prompt.
