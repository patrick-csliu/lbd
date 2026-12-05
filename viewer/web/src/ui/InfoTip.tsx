/** An ⓘ whose words are its tooltip: shown when pointed at, and when it has the keyboard's focus
 *  (Tab reaches it; a plain tooltip shows only for the pointer). Screen readers read the words. */
export function InfoTip({ text, className }: { text: string; className?: string }) {
  return (
    <span className={"info-tip" + (className ? ` ${className}` : "")} tabIndex={0} role="img" aria-label={text} title={text} data-tip={text}>
      ⓘ
    </span>
  );
}
