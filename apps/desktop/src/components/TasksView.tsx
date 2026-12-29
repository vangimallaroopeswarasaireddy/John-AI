import { FormEvent, useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Circle, Plus, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import type { TaskItem } from '../types';

export function TasksView() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [title, setTitle] = useState('');
  const [priority, setPriority] = useState<TaskItem['priority']>('medium');
  const [error, setError] = useState<string | null>(null);

  const loadTasks = useCallback(async () => {
    try {
      setTasks(await api.listTasks());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load tasks.');
    }
  }, []);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setError(null);
    try {
      const created = await api.createTask({ title: title.trim(), priority });
      setTasks((prev) => [created, ...prev]);
      setTitle('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create task.');
    }
  };

  const toggleDone = async (task: TaskItem) => {
    try {
      const updated = await api.updateTask(task.id, { completed: !task.completed });
      setTasks((prev) => prev.map((t) => (t.id === task.id ? updated : t)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update task.');
    }
  };

  const removeTask = async (id: number) => {
    try {
      await api.deleteTask(id);
      setTasks((prev) => prev.filter((t) => t.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete task.');
    }
  };

  const pendingCount = tasks.filter((t) => !t.completed).length;

  return (
    <div className="glass-panel flex h-full flex-col rounded-2xl p-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-white">
            PRODUCTIVITY TASKS
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            {pendingCount} active • {tasks.length} total synced with backend
          </p>
        </div>
      </div>

      <form onSubmit={handleAdd} className="mt-4 flex flex-wrap gap-2">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Add a task for JOHN to track..."
          className="flex-1 min-w-[220px] rounded-xl border border-slate-700/80 bg-slate-900/85 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
        />
        <select
          value={priority}
          onChange={(e) => setPriority(e.target.value as TaskItem['priority'])}
          className="rounded-xl border border-slate-700/80 bg-slate-900/85 px-3 py-2 text-sm text-slate-100 outline-none"
        >
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
        </select>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-xl bg-cyan-500/20 px-4 py-2 text-sm font-semibold text-cyan-200 ring-1 ring-cyan-400/40 hover:bg-cyan-500/30"
        >
          <Plus className="h-4 w-4" /> Add
        </button>
      </form>

      {error && (
        <p className="mt-3 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
          {error}
        </p>
      )}

      <div className="mt-4 flex-1 space-y-2 overflow-y-auto pr-1">
        {tasks.length === 0 && (
          <div className="rounded-xl border border-dashed border-slate-800/80 p-8 text-center text-xs text-slate-400">
            No tasks yet. Create one above.
          </div>
        )}
        {tasks.map((task) => (
          <div
            key={task.id}
            className="flex items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-slate-900/65 px-4 py-3 transition hover:border-cyan-400/35"
          >
            <button
              type="button"
              onClick={() => toggleDone(task)}
              className="flex flex-1 items-center gap-3 text-left"
            >
              {task.completed ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              ) : (
                <Circle className="h-4 w-4 shrink-0 text-cyan-400" />
              )}
              <span
                className={`text-sm ${
                  task.completed ? 'line-through text-slate-500' : 'text-slate-100'
                }`}
              >
                {task.title}
              </span>
            </button>
            <span
              className={`rounded-full px-2 py-0.5 font-mono text-[10px] uppercase ${
                task.priority === 'high'
                  ? 'bg-rose-500/15 text-rose-300'
                  : task.priority === 'medium'
                  ? 'bg-amber-500/15 text-amber-300'
                  : 'bg-slate-700/50 text-slate-300'
              }`}
            >
              {task.priority}
            </span>
            <button
              type="button"
              onClick={() => removeTask(task.id)}
              className="rounded-md p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
              title="Delete task"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
