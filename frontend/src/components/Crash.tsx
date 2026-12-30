import { Component, type ReactNode } from 'react'
import { Button } from './ui/button'

/** Shown instead of a blank page. A new deployment can also remove files an open tab still expects. */
export class Crash extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (!this.state.failed) return this.props.children
    return <main role="alert" className="mx-auto max-w-lg px-6 py-24">
      <h1 className="text-3xl font-semibold tracking-tight">This page stopped working</h1>
      <p className="mt-3 text-soft">Reload to continue. An open contract and its decisions are kept in the tab only, so you will need to open it again.</p>
      <Button className="mt-6" onClick={() => location.reload()}>Reload</Button>
    </main>
  }
}
