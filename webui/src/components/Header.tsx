import { Film } from "lucide-react"

export function Header() {
  return <header className="flex items-center gap-3 border-b border-border bg-surface/50 px-5 py-4 backdrop-blur-sm">
    <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-pink-500/10"><Film className="h-5 w-5 text-pink-500" strokeWidth={1.5}/></div>
    <div><h1 className="text-lg font-semibold text-slate-50">Movie Narrator</h1><p className="text-xs text-slate-500">Full-length storyteller</p></div>
  </header>
}
