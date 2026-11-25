// Labels changed (in this page or another, F-2009): the viewer tells every page ("labels_changed"),
// App passes it on here, and what shows labels (Explore's Labels tab) reads them again.

type Listener = (paths: string[] | null) => void;
const listeners = new Set<Listener>();

/** `paths`: the files whose labels changed (their identical copies too), or null: many files. */
export function labelsChanged(paths: string[] | null): void {
  for (const l of [...listeners]) l(paths);
}

/** Call `listener` whenever labels change; returns the function that stops it. */
export function onLabelsChanged(listener: Listener): () => void {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}
