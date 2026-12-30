import { useEffect, useState, useCallback } from 'react'
const origin = (
  import.meta.env.VITE_CHAT_URL ||
  location.protocol + '//' + location.hostname + ':8000/api/chat'
).replace(/\/chat$/, '/chats')
const token =
  localStorage.getItem('relay-owner') ||
  Array.from(crypto.getRandomValues(new Uint8Array(32)), (x) =>
    x.toString(16).padStart(2, '0'),
  ).join('')
localStorage.setItem('relay-owner', token)
async function api(path = '', method = 'GET', body) {
  const headers = { 'X-Workspace': token }
  if (body && !(body instanceof File)) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }
  const response = await fetch(origin + path, { method, body, headers })
  const value = await response.json()
  if (!response.ok) throw Error(value.detail || 'Request failed')
  return value
}
export function Workspace({ bot, s, reset }) {
  const [list, setList] = useState([]),
    [filter, search] = useState(''),
    [busy, wait] = useState(false)
  const c = s.current,
    path = '/' + c?._id
  const fail = useCallback((e) => bot.set({ notice: e.message }), [bot])
  const open = useCallback(
    async (id) => {
      bot.stopMic(false)
      bot.cancel()
      bot.editTurn(null)
      reset('')
      const current = await api('/' + id)
      const rows = current.turns.flatMap((t, i) =>
        ['user', 'assistant'].map((role) => ({
          role,
          id: -1 - i,
          turn: t._id,
          content: t[role],
          refs: role === 'assistant' ? t.refs : [],
        })),
      )
      bot.set({ current, rows, notice: '', metrics: {} })
      localStorage.setItem('relay-current', id)
    },
    [bot, reset],
  )
  useEffect(() => {
    let alive = true
    bot.bindWorkspace(token, async () => {
      try {
        const all = await api()
        if (!alive) return
        setList(all)
        const current = bot.state.current
        const latest = all.find((t) => t._id === current?._id)
        if (latest) bot.set({ current: { ...current, ...latest } })
        if (!bot.state.current) {
          const target =
            all.find((t) => t._id === localStorage.getItem('relay-current')) ||
            all.find((t) => !t.archived) ||
            (await api('', 'POST'))
          if (alive) await open(target._id)
        }
      } catch (e) {
        fail(e)
      }
    })
    bot.refresh()
    return () => {
      alive = false
    }
  }, [bot, fail, open])
  async function act(fn) {
    wait(true)
    bot.set({ indexing: true })
    bot.stopMic(false)
    try {
      await fn()
      await bot.refresh()
    } catch (e) {
      fail(e)
    } finally {
      wait(false)
      bot.set({ indexing: false })
    }
  }
  const change = (fields) =>
    act(async () => {
      await api(path, 'PATCH', fields)
      await open(c._id)
    })
  return (
    <fieldset
      className="library"
      disabled={busy || s.phase !== 'Ready' || s.opening}
    >
      <button
        onClick={() => act(async () => open((await api('', 'POST'))._id))}
      >
        ＋ New chat
      </button>
      <details>
        <summary>History</summary>
        <input
          type="search"
          placeholder="Search titles"
          value={filter}
          onChange={(e) => search(e.target.value)}
        />
        {[...list]
          .sort((a, b) => Number(b.pinned) - Number(a.pinned))
          .filter((t) => t.title.toLowerCase().includes(filter.toLowerCase()))
          .map((t) => (
            <button key={t._id} onClick={() => act(() => open(t._id))}>
              {t.pinned ? '★ ' : ''}
              {t.archived ? 'Archived · ' : ''}
              {t.title}
            </button>
          ))}
      </details>
      {c && (
        <details>
          <summary>Manage</summary>
          <button
            onClick={() => {
              const title = prompt('Chat title', c.title)
              if (title) change({ title })
            }}
          >
            Rename
          </button>
          <button onClick={() => change({ pinned: !c.pinned })}>
            {c.pinned ? 'Unpin' : 'Pin'}
          </button>
          <button onClick={() => change({ archived: !c.archived })}>
            {c.archived ? 'Restore' : 'Archive'}
          </button>
          <button
            onClick={() =>
              confirm('Delete conversation and its files?') &&
              act(async () => {
                await api(path, 'DELETE')
                bot.set({ current: null, rows: [] })
              })
            }
          >
            Delete
          </button>
        </details>
      )}
      {c && (
        <label>
          ＋ File
          <input
            hidden
            type="file"
            accept=".pdf,.docx,.txt,.csv,.xlsx"
            onChange={(e) => {
              const file = e.target.files[0]
              e.target.value = ''
              if (file)
                act(async () => {
                  await api(
                    path + '/documents?name=' + encodeURIComponent(file.name),
                    'POST',
                    file,
                  )
                  await open(c._id)
                })
            }}
          />
        </label>
      )}
      {busy && <span>Working…</span>}
      {!!c?.files.length && (
        <>
          <button onClick={() => change({ grounded: !c.grounded })}>
            {c.grounded ? 'Document mode' : 'General mode'}
          </button>
          {c.files.map((f) => (
            <button
              key={f._id}
              title="Remove document"
              onClick={() =>
                confirm(
                  'Remove file and clear citation previews? Existing chat text stays.',
                ) &&
                act(async () => {
                  await api(path + '/documents/' + f._id, 'DELETE')
                  await open(c._id)
                })
              }
            >
              {f.name} ×
            </button>
          ))}
        </>
      )}
    </fieldset>
  )
}
export function Actions({ row, bot, s, i }) {
  const [copied, set] = useState(false)
  return (
    <div className="actions">
      <button
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(row.content)
            set(true)
            setTimeout(() => set(false), 1400)
          } catch {
            bot.set({ notice: 'Clipboard access denied.' })
          }
        }}
      >
        {copied ? 'Copied' : 'Copy'}
      </button>
      {row.role === 'user' && row.turn && (
        <button
          disabled={s.phase !== 'Ready' || s.indexing}
          onClick={() => {
            const q = prompt(
              'Edit and regenerate from here. Later messages will leave this thread.',
              row.content,
            )
            if (q?.trim() && q.length <= 4000) {
              bot.editTurn(row.turn)
              bot.set({ rows: s.rows.slice(0, i) })
              void bot.type(q)
            }
          }}
        >
          Edit
        </button>
      )}
      {row.refs?.map((ref, n) => (
        <details key={n}>
          <summary>
            {ref.name} · {ref.location}
          </summary>
          {ref.excerpt}
        </details>
      ))}
    </div>
  )
}
