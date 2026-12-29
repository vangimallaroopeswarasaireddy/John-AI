import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Download, Plus, Search, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import type { MemoryItem } from '../types';

export function MemoryView() {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [query, setQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [category, setCategory] = useState<MemoryItem['category']>('preference');
  const [tags, setTags] = useState('');
  const [status, setStatus] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const loadMemories = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listMemories(query || undefined, categoryFilter);
      setMemories(data);
    } catch (err) {
      setStatus(err instanceof Error ? err.message : 'Failed to load memories');
    } finally {
      setLoading(false);
    }
  }, [query, categoryFilter]);

  useEffect(() => {
    loadMemories();
  }, [loadMemories]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !content.trim()) return;
    try {
      await api.createMemory({
        category,
        title: title.trim(),
        content: content.trim(),
        tags: tags
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
      });
      setTitle('');
      setContent('');
      setTags('');
      setStatus('Memory saved and approved for assistant context.');
      loadMemories();
    } catch (err) {
      setStatus(err instanceof Error ? err.message : 'Could not save memory');
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.deleteMemory(id);
      setMemories((prev) => prev.filter((m) => m.id !== id));
    } catch (err) {
      setStatus(err instanceof Error ? err.message : 'Could not delete memory');
    }
  };

  const handleExport = async () => {
    try {
      const payload = await api.exportMemories();
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'john-ai-memories.json';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setStatus(err instanceof Error ? err.message : 'Export failed');
    }
  };

  return (
    <div className="grid h-full grid-cols-1 gap-4 lg:grid-cols-3">
      <div className="glass-panel rounded-2xl p-5 lg:col-span-1">
        <h2 className="text-sm font-semibold tracking-tight text-white">ADD MEMORY</h2>
        <p className="mt-1 text-xs text-slate-400">
          Only user-approved memories are injected into JOHN&apos;s reasoning context.
        </p>

        <form onSubmit={handleCreate} className="mt-4 space-y-3">
          <div>
            <label className="mb-1 block text-xs text-slate-300">Category</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value as MemoryItem['category'])}
              className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
            >
              <option value="preference">Preference</option>
              <option value="project">Project</option>
              <option value="personal">Personal</option>
              <option value="fact">Fact</option>
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-300">Title</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Preferred coding style"
              className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-300">Content</label>
            <textarea
              rows={4}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Information JOHN should remember..."
              className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-300">Tags (comma-separated)</label>
            <input
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              placeholder="python, workflow, desktop"
              className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
            />
          </div>

          <button
            type="submit"
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500/20 py-2.5 text-sm font-semibold text-cyan-200 ring-1 ring-cyan-400/40 transition hover:bg-cyan-500/30"
          >
            <Plus className="h-4 w-4" /> Save Approved Memory
          </button>
        </form>

        {status && (
          <p className="mt-3 rounded-lg border border-slate-800/80 bg-cyan-950/40 px-3 py-2 text-xs text-cyan-200">
            {status}
          </p>
        )}
      </div>

      <div className="glass-panel flex flex-col rounded-2xl p-5 lg:col-span-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold tracking-tight text-white">MEMORY VAULT</h2>
          <button
            type="button"
            onClick={handleExport}
            className="flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-900/70 px-3 py-1.5 text-xs text-cyan-200 transition hover:bg-cyan-500/20"
          >
            <Download className="h-3.5 w-3.5" /> Export JSON
          </button>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search memories..."
              className="w-full rounded-lg border border-slate-800/80 bg-slate-900/80 py-2 pl-9 pr-3 text-sm text-slate-100 outline-none focus:border-sky-500"
            />
          </div>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-slate-800/80 bg-slate-900/80 px-3 py-2 text-sm text-slate-100 outline-none"
          >
            <option value="all">All Categories</option>
            <option value="preference">Preference</option>
            <option value="project">Project</option>
            <option value="personal">Personal</option>
            <option value="fact">Fact</option>
          </select>
        </div>

        <div className="mt-4 flex-1 space-y-2.5 overflow-y-auto pr-1">
          {loading && <p className="text-xs text-slate-400">Loading memory vault...</p>}
          {!loading && memories.length === 0 && (
            <div className="rounded-xl border border-dashed border-slate-800/80 p-8 text-center text-xs text-slate-400">
              No saved memories match this filter yet.
            </div>
          )}
          {memories.map((item) => (
            <div
              key={item.id}
              className="rounded-xl border border-slate-800/80 bg-slate-900/65 p-4 transition hover:border-cyan-400/35"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="inline-block rounded bg-cyan-500/15 px-2 py-0.5 font-mono text-[10px] uppercase text-cyan-300">
                    {item.category}
                  </span>
                  <h3 className="mt-1.5 text-sm font-semibold text-slate-100">{item.title}</h3>
                </div>
                <button
                  type="button"
                  onClick={() => handleDelete(item.id)}
                  className="rounded-md p-1.5 text-slate-400 transition hover:bg-rose-500/20 hover:text-rose-300"
                  title="Delete memory"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-300">{item.content}</p>
              {item.tags.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {item.tags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-full bg-slate-800/80 px-2 py-0.5 text-[10px] text-slate-400"
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
