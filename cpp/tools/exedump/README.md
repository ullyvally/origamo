# ORIGAMO DOS data-segment dump

This diagnostic parses the MZ header, locates the unique NUL-terminated `.itm`
literal, derives the load-image DS base from its proven runtime offset
`DS:2a3c`, validates three literals, and performs bounds-checked DS-relative
reads.

```sh
python3 origamo_ds_dump.py ../../../original_files/ORIGAMOU.EXE info
python3 origamo_ds_dump.py ../../../original_files/ORIGAMOU.EXE strings 0x574 119
python3 origamo_ds_dump.py ../../../original_files/ORIGAMOU.EXE strings 0x662 119
python3 origamo_ds_dump.py ../../../original_files/ORIGAMOU.EXE strings 0x760 128
python3 origamo_ds_dump.py ../../../original_files/ORIGAMOU.EXE records 0x1aa8 50
python3 origamo_ds_dump.py ../../../original_files/ORIGAMOU.EXE bytes 0x185c 0xc0
```

The tool deliberately reports raw pointers, strings, words, and bytes. It does
not assign gameplay meanings not established by executable code.
