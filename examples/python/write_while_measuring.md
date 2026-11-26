1. *The Writer* takes the same calls as a dataset. Give every axis and value first (a value
   without data), then `write` each point as it is measured.
2. *While it runs* the file is `ramp.lbd.writing`: LBD Viewer shows it growing, with a status line,
   and scripts can read it. When the Writer finishes, it becomes `ramp.lbd`.
3. *A stop halfway* (an error, a crash) leaves the `.writing` file with everything written so far;
   `writing_status` says `stopped`. In MATLAB, call `abort` in the `catch`.
4. *Recover* makes it an `.lbd` file; the points never measured are `NaN`.

More: [Writing while measuring](../../getting-started/writing-while-measuring.md).
