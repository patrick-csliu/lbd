// Repair (plan 24, decision 5; spec §7.1): a finished file a program stopped while changing it
// keeps HDF5's "open for writing" mark, and every reader refuses it with lbd's words. Its data is
// most likely intact; Repair (POST /api/file/repair, lbd.recover) copies it, clears the mark on
// the copy, checks it, and puts it in the file's place. The Library, Explore and Figure offer it
// beside their error, only for that error.

import { useState } from "react";
import { api } from "./api";

/** lbd's words for a file left with the mark (not one held by a program now). */
export function needsRepair(error: string | null | undefined): boolean {
  return !!error && /still marks it as open for writing/i.test(error);
}

/** The Repair button: `onRepaired` reads the file again; a refusal is given to `onError` as said. */
export function RepairButton({ path, onRepaired, onError }: { path: string; onRepaired: () => void; onError: (message: string) => void }) {
  const [busy, setBusy] = useState(false);
  const repair = async () => {
    setBusy(true);
    try {
      await api.repairFile(path);
      onRepaired();
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <button
      className="primary"
      disabled={busy}
      onClick={repair}
      title="Copies the file, clears HDF5's mark on the copy, checks that it reads, and puts it in the file's place"
    >
      {busy ? "Repairing…" : "Repair"}
    </button>
  );
}
