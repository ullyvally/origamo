# Overlapping level setup-name windows at DS:0490/0492

The two code bases are not independent tables. They are adjacent windows into
one contiguous pointer sequence:

```text
DS:7714 != 0: pointer = word[DS:0490 + 2*DS:075a]
DS:7714 == 0: pointer = word[DS:0492 + 2*DS:075a]
```

Thus the second condition selects the next word of the same sequence. Static
recovery from `DS:0490` through the start of `DS:0574` yields 114 pointers:
an initial empty string followed by `tut3`, `tut1`, `tut2`, three-name groups
such as `demon1..3`, and later `cs7a..c`, `story1..3`, `mummy1..3`, and
`totem1..3`.

`FUN_1000_0508` passes the selected string to `FUN_16e5_03d0(param,0x0e,10)`.
That callee is in the recovered graphics-resource setup family, and subsequent
code resolves CEP images and populates `DS:7ad4`; consequently these are
**graphics setup basenames** (probable semantic, confirmed consumer). The legal
range is not all 119 ordinals: the contiguous region contains only 114 words,
and `DS:7714` shifts the usable window by one. The exact mode/story conditions
that constrain `DS:075a` for this access remain UNKNOWN; no out-of-range use is
asserted.

For the concrete ordinal 14 binding, the two alternatives are `buddha1`
(`DS:7714!=0`) and `buddha2` (`DS:7714==0`). Which branch applies to the initial
reachable case is still UNKNOWN.

## Complete contiguous pointer region

| word index from DS:0490 | pointer | string |
|---:|---:|---|
| 0 | `0886` | `` |
| 1 | `0887` | `tut3` |
| 2 | `088c` | `tut1` |
| 3 | `0891` | `tut2` |
| 4 | `0896` | `demon1` |
| 5 | `089d` | `demon2` |
| 6 | `08a4` | `demon3` |
| 7 | `08ab` | `alice1` |
| 8 | `08b2` | `alice2` |
| 9 | `08b9` | `alice3` |
| 10 | `08c0` | `demon3` |
| 11 | `08c7` | `demon2` |
| 12 | `08ce` | `demon3` |
| 13 | `08d5` | `elep1` |
| 14 | `08db` | `buddha1` |
| 15 | `08e3` | `buddha2` |
| 16 | `08eb` | `buddha3` |
| 17 | `08f3` | `dragon1` |
| 18 | `08fb` | `dragon2` |
| 19 | `0903` | `dragon3` |
| 20 | `090b` | `elep1` |
| 21 | `0911` | `elep2` |
| 22 | `0917` | `elep3` |
| 23 | `091d` | `fish3` |
| 24 | `0923` | `fish2` |
| 25 | `0929` | `fish3` |
| 26 | `092f` | `vul1` |
| 27 | `0934` | `vul2` |
| 28 | `0939` | `vul3` |
| 29 | `093e` | `brain1` |
| 30 | `0945` | `brain2` |
| 31 | `094c` | `brain3` |
| 32 | `0953` | `viper1` |
| 33 | `095a` | `viper2` |
| 34 | `0961` | `viper3` |
| 35 | `0968` | `lung1` |
| 36 | `096e` | `lung2` |
| 37 | `0974` | `lung3` |
| 38 | `097a` | `pyr1` |
| 39 | `097f` | `pyr2` |
| 40 | `0984` | `pyr3` |
| 41 | `0989` | `elcas1` |
| 42 | `0990` | `elcas2` |
| 43 | `0997` | `elcas3` |
| 44 | `099e` | `eyes1` |
| 45 | `09a4` | `eyes2` |
| 46 | `09aa` | `eyes3` |
| 47 | `09b0` | `heart1` |
| 48 | `09b7` | `heart2` |
| 49 | `09be` | `heart3` |
| 50 | `09c5` | `sha1` |
| 51 | `09ca` | `sha2` |
| 52 | `09cf` | `sha3` |
| 53 | `09d4` | `cs7a` |
| 54 | `09d9` | `cs7b` |
| 55 | `09de` | `cs7c` |
| 56 | `09e3` | `cs5a` |
| 57 | `09e8` | `cs5b` |
| 58 | `09ed` | `cs5c` |
| 59 | `09f2` | `cs6a` |
| 60 | `09f7` | `cs6b` |
| 61 | `09fc` | `cs6c` |
| 62 | `0a01` | `tod1` |
| 63 | `0a06` | `tod2` |
| 64 | `0a0b` | `tod3` |
| 65 | `0a10` | `tol1` |
| 66 | `0a15` | `tol2` |
| 67 | `0a1a` | `tol3` |
| 68 | `0a1f` | `sis1` |
| 69 | `0a24` | `sis2` |
| 70 | `0a29` | `sis3` |
| 71 | `0a2e` | `for1` |
| 72 | `0a33` | `for2` |
| 73 | `0a38` | `for3` |
| 74 | `0a3d` | `sphynx1` |
| 75 | `0a45` | `sphynx2` |
| 76 | `0a4d` | `sphynx3` |
| 77 | `0a55` | `drag1` |
| 78 | `0a5b` | `drag2` |
| 79 | `0a61` | `drag3` |
| 80 | `0a67` | `drag4` |
| 81 | `0a6d` | `drag5` |
| 82 | `0a73` | `drag6` |
| 83 | `0a79` | `sheba1` |
| 84 | `0a80` | `sheba2` |
| 85 | `0a87` | `sheba3` |
| 86 | `0a8e` | `story1` |
| 87 | `0a95` | `story2` |
| 88 | `0a9c` | `story3` |
| 89 | `0aa3` | `mummy1` |
| 90 | `0aaa` | `mummy2` |
| 91 | `0ab1` | `mummy3` |
| 92 | `0ab8` | `know1` |
| 93 | `0abe` | `know2` |
| 94 | `0ac4` | `know3` |
| 95 | `0aca` | `ignore1` |
| 96 | `0ad2` | `ignore2` |
| 97 | `0ada` | `ignore3` |
| 98 | `0ae2` | `elron1` |
| 99 | `0ae9` | `elron2` |
| 100 | `0af0` | `elron3` |
| 101 | `0af7` | `story1` |
| 102 | `0afe` | `story2` |
| 103 | `0b05` | `story3` |
| 104 | `0b0c` | `totem1` |
| 105 | `0b13` | `totem2` |
| 106 | `0b1a` | `totem3` |
| 107 | `0b21` | `out1` |
| 108 | `0b26` | `out2` |
| 109 | `0b2b` | `out3` |
| 110 | `0b30` | `out1` |
| 111 | `0b35` | `out2` |
| 112 | `0b3a` | `out3` |
| 113 | `0b3f` | `totem3` |
