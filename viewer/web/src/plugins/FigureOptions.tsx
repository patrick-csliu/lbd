// The Figure page's controls for what plugins add to a figure's view (plan 30h, finding 4), under
// Data: the chosen plugin plot type's own options (`lbd."<plugin id>:<name>"`), the plot options
// plugins add to this plot type (`lbd.<kind>.plugins."<plugin id>:<name>"`, a tick each) and the
// drawing additions (`drawings`, + Add drawing). Each form is drawn from the manifest's JSON
// Schemas (SchemaForm), from the plugins that are on; nothing is shown without plugins. The
// figure is drawn by the server, as for every other setting; View as JSON… shows the same view.

import type { JsonObject, PlotSpec } from "../api";
import type { SchemaNode } from "../jsonTools";
import { SchemaForm } from "../SchemaForm";
import { RemoveButton } from "../ui/buttons";
import { apart, contributions, usePlugins } from "./plugins";
import type { Plugin } from "./plugins";

type Options = Record<string, JsonObject>;
interface Drawing {
  type: string;
  options?: JsonObject;
}

const schemaOf = (options: Options | undefined) => ({ type: "object", properties: options ?? {} }) as SchemaNode;
const isObj = (v: unknown): v is JsonObject => v !== null && typeof v === "object" && !Array.isArray(v);
const has = (options: Options | undefined) => Object.keys(options ?? {}).length > 0;

/** A patch setting the options at `lbd.<key>` option by option (a removed one: null), as the
 *  page's changes are kept: one setting per option (figureState.ts DEPTH). */
function optionsPatch(key: string, before: JsonObject, after: JsonObject): PlotSpec {
  const writes: Record<string, unknown> = {};
  for (const k of Object.keys(before)) if (!(k in after)) writes[k] = null;
  for (const [k, v] of Object.entries(after)) writes[k] = v;
  return { lbd: { [key]: writes } } as PlotSpec;
}

export function FigurePluginOptions({
  kind,
  spec,
  update,
  notes = [],
}: {
  kind: string;
  spec: PlotSpec;
  update: (p: PlotSpec) => void;
  /** the drawings' notes from the last figure (RenderResult.drawing_notes): in each drawing's box */
  notes?: { index: number; text: string }[];
}) {
  const { on } = usePlugins();
  const lbd = (isObj((spec as JsonObject).lbd) ? (spec as JsonObject).lbd : {}) as JsonObject;
  const own = (key: string): JsonObject => (isObj(lbd[key]) ? lbd[key] : {});

  // the plugin plot type drawn now, with its options
  const plotType = contributions(on, "plot_types").find(({ plugin, part }) => `${plugin.id}:${part.name}` === kind);
  // the plot options plugins add to this plot type: on when the view has them
  const chosen = isObj(own(kind).plugins) ? (own(kind).plugins as JsonObject) : {};
  const plotOptions = contributions(on, "plot_options").filter(({ part }) => part.kinds.includes(kind));
  const setPlotOptions = (next: JsonObject) => update({ lbd: { [kind]: { plugins: Object.keys(next).length ? next : null } } } as PlotSpec);
  // the drawing additions: those in the view (any type), and those offered on this plot type
  const drawings = (Array.isArray((spec as JsonObject).drawings) ? (spec as JsonObject).drawings : []) as unknown as Drawing[];
  const additions = contributions(on, "drawing_additions").filter(({ part }) => (part.offered_on ?? ["curve"]).includes(kind));
  const addition = (type: string) => contributions(on, "drawing_additions").find(({ plugin, part }) => `${plugin.id}:${part.name}` === type);
  const setDrawings = (next: Drawing[]) => update({ drawings: next.length ? next : null } as unknown as PlotSpec);

  if (!(plotType && has(plotType.part.options)) && !plotOptions.length && !additions.length && !drawings.length) return null;
  const from = (plugin: Plugin) => `from ${plugin.name} (a plugin)`;
  return (
    <div className="plugin-view-options" role="group" aria-label="From plugins">
      {plotType && has(plotType.part.options) && (
        <div className="plugin-view-part" role="group" aria-label={`${plotType.part.title} options`} title={from(plotType.plugin)}>
          <strong className="small">{plotType.part.title}</strong>
          <SchemaForm schema={schemaOf(plotType.part.options)} value={own(kind)} onChange={(v) => update(optionsPatch(kind, own(kind), v))} label="this plot" />
        </div>
      )}
      {plotOptions.map(({ plugin, part }) => {
        const key = `${plugin.id}:${part.name}`;
        const value = isObj(chosen[key]) ? (chosen[key] as JsonObject) : null;
        return (
          <div key={key} className="plugin-view-part" role="group" aria-label={part.title}>
            <label className="check" title={`${part.help ? `${part.help} ` : ""}${from(plugin)}`}>
              <input
                type="checkbox"
                checked={value !== null}
                onChange={(e) => {
                  const next = { ...chosen };
                  if (e.target.checked) next[key] = {};
                  else delete next[key];
                  setPlotOptions(next);
                }}
              />{" "}
              {apart(plotOptions, { plugin, part })}
            </label>
            {value !== null && has(part.options) && (
              <SchemaForm schema={schemaOf(part.options)} value={value} onChange={(v) => setPlotOptions({ ...chosen, [key]: v })} label="this plot" />
            )}
          </div>
        );
      })}
      {drawings.map((d, i) => {
        const known = addition(d.type);
        const title = known?.part.title ?? d.type;
        return (
          <div key={i} className="plugin-view-part" role="group" aria-label={`Drawing: ${title}`}>
            <div className="row">
              <strong className="small" title={known ? from(known.plugin) : "Its plugin isn't on here: it isn't drawn"}>
                {title}
              </strong>
              {!known && <span className="muted small"> (its plugin isn't on)</span>}
              <span className="spacer" />
              <RemoveButton what={`the drawing ${title}`} onClick={() => setDrawings(drawings.filter((_, j) => j !== i))} />
            </div>
            {/* what it doesn't draw here, and why: plain words, not a warning about the figure (plan 41) */}
            {notes
              .filter((n) => n.index === i)
              .map((n) => (
                <p key={n.text} className="muted small drawing-note" role="status">
                  {n.text}
                </p>
              ))}
            {known && has(known.part.options) && (
              <SchemaForm
                schema={schemaOf(known.part.options)}
                value={isObj(d.options) ? d.options : {}}
                onChange={(v) => setDrawings(drawings.map((x, j) => (j === i ? { type: x.type, options: v } : x)))}
                label="this plot"
              />
            )}
          </div>
        );
      })}
      {additions.length > 0 && (
        <select
          aria-label="Add a drawing"
          value=""
          onChange={(e) => e.target.value && setDrawings([...drawings, { type: e.target.value, options: {} }])}
        >
          <option value="">+ Add drawing…</option>
          {additions.map(({ plugin, part }) => (
            <option key={`${plugin.id}:${part.name}`} value={`${plugin.id}:${part.name}`} title={from(plugin)}>
              {apart(additions, { plugin, part })}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}
