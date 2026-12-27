def test_import_and_constants():
    from origamo_ai import ActionKind, Difficulty, EpisodeStatus
    assert int(ActionKind.LEFT_CLICK)==1
    assert int(Difficulty.EASY)==1
    assert int(EpisodeStatus.TRUNCATED)==3
