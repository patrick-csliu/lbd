1. *Open, don't load.* `open` reads the file's structure (axes, units, metadata) and leaves the
   values' data in the file.
2. *Read what you index.* A value's data is an on-disk array: its shape is known at once, and
   indexing it reads only that part (here one row of 5000 numbers, then one number).
3. *Close* the file when done (in Julia, the end of the `do` block does it). What was read stays
   usable.

More: [Large files](../../getting-started/large-files.md).
