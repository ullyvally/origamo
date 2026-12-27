# itmdump

Strict structural diagnostic for original `GL00_ITM.000` members. It performs
the confirmed GL00 lookup and DCL expansion (`DOG.ITM` is the confirmed raw
exception), validates `uint16 count + count * 12` exactly, and prints the six
words without assigning unsupported semantics.

```sh
make
./itmdump ../../../original_files/GL00_ITM.000 A.ITM
```
