// A part of one tab that hit a programming error shows the error in its place, with a way back,
// instead of taking the whole viewer page down with every open tab's unsaved work (F-1406).

import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";

interface Props {
  /** What this part is, for the message ("These controls"). */
  what: string;
  /** Tried when the error is shown again: e.g. Undo the last change. */
  onBack?: { label: string; run: () => void };
  /** A new value (e.g. the settings shown) clears the error and draws the part again. */
  resetKey: unknown;
  children: ReactNode;
}

export class TabBoundary extends Component<Props, { error: Error | null; key: unknown }> {
  state = { error: null as Error | null, key: this.props.resetKey };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  static getDerivedStateFromProps(props: Props, state: { error: Error | null; key: unknown }) {
    return props.resetKey !== state.key ? { error: null, key: props.resetKey } : null;
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`${this.props.what} failed:`, error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div className="error-box" role="alert">
        <strong>{this.props.what} can't be shown:</strong> {error.message}. The rest of the page and its tabs are fine.{" "}
        {this.props.onBack && <button onClick={this.props.onBack.run}>{this.props.onBack.label}</button>}
      </div>
    );
  }
}
