import { createPortal } from 'react-dom'
import { useEffect, useRef, useState, useCallback } from 'react'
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
function Panel({ title, action, initial, note, cancel, submit, disabled }) {
  const ref = useRef(null)
  const [value, setValue] = useState(initial)
  const edit = action === 'Regenerate'
  const Field = edit ? 'textarea' : 'input'
  useEffect(() => {
    const el = ref.current
    el.showModal()
    el.querySelector('input,textarea')?.select()
    return () => el.close()
  }, [])
  return createPortal(
    <dialog ref={ref} className="modal" aria-label={title} onCancel={cancel}>
      <form
        className="modal-box"
        onSubmit={(e) => {
          e.preventDefault()
          if (disabled || (initial !== undefined && !value.trim())) return
          cancel()
          submit(value?.trim())
        }}
      >
        <h2>{title}</h2>
        {note && (
          <p style={{ overflowWrap: 'anywhere', marginTop: 12 }}>{note}</p>
        )}
        {initial !== undefined && (
          <Field
            className={(edit ? 'textarea' : 'input') + ' w-full mt-4'}
            aria-label={edit ? 'Message to edit' : 'Chat title'}
            maxLength={edit ? 4000 : 90}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        )}
        <div className="modal-action">
          <button type="button" className="btn btn-ghost" onClick={cancel}>
            Cancel
          </button>
          <button
            className={
              'btn ' + (initial === undefined ? 'btn-error' : 'btn-primary')
            }
            disabled={disabled || (initial !== undefined && !value.trim())}
          >
            {action}
          </button>
        </div>
      </form>
    </dialog>,
    document.body,
  )
}
export function Workspace({ bot, s, reset, close, tools }) {
  const [panel, setPanel] = useState(null)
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
            all[0] ||
            (await api('', 'POST'))
          if (alive) {
            await open(target._id)
            if (!all.some((t) => t._id === target._id))
              setList([target, ...all])
          }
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
  function updateChat(chat, fields) {
    return act(() => api('/' + chat._id, 'PATCH', fields))
  }
  function deleteChat(chat) {
    act(async () => {
      await api('/' + chat._id, 'DELETE')
      if (chat._id === c?._id) {
        reset('')
        bot.editTurn(null)
        bot.set({ current: null, rows: [], metrics: {} })
      }
    })
  }
  const disabled = busy || s.phase !== 'Ready' || s.opening
  const matches = list.filter((t) =>
    t.title.toLowerCase().includes(filter.trim().toLowerCase()),
  )
  const groups = ['Current', 'Pinned', 'Recent']
  const group = (t) => (t._id === c?._id ? 0 : t.pinned ? 1 : 2)
  return (
    <>
      <fieldset className="library" disabled={disabled}>
        <button
          className="btn btn-primary"
          onClick={() =>
            act(async () => {
              search('')
              await open((await api('', 'POST'))._id)
              close()
            })
          }
        >
          ＋ New chat
        </button>
        <input
          type="search"
          className="input input-sm"
          aria-label="Search chats"
          placeholder="Search chats"
          value={filter}
          onChange={(e) => search(e.target.value)}
        />
        <nav
          aria-label="Conversations"
          onScroll={(e) =>
            e.currentTarget.querySelector(':popover-open')?.hidePopover()
          }
        >
          {!c && !s.notice && <div className="skeleton h-10" />}
          {c && !matches.length && <p>No matching chats</p>}
          {groups.map((title, n) => {
            const chats = matches.filter((t) => group(t) === n)
            if (!chats.length) return null
            return (
              <div key={title}>
                <h3>{title}</h3>
                {chats.map((t) => (
                  <div className="chat-entry" key={t._id}>
                    <button
                      className={
                        'btn btn-ghost thread ' + (n === 0 ? 'chosen' : '')
                      }
                      title={t.title}
                      aria-current={n === 0 ? 'page' : undefined}
                      onClick={() =>
                        act(async () => {
                          await open(t._id)
                          close()
                        })
                      }
                    >
                      {t.pinned && (
                        <i
                          role="img"
                          aria-label="Pinned chat"
                          title="Pinned"
                          style={{ flexShrink: 0, fontStyle: 'normal' }}
                        >
                          📌
                        </i>
                      )}
                      <span style={{ flex: 1, textAlign: 'left' }}>
                        {t.title}
                      </span>
                      <small>
                        {new Date(t.updated * 1000).toLocaleDateString(
                          'en-GB',
                          {
                            day: 'numeric',
                            month: 'short',
                          },
                        )}
                      </small>
                    </button>
                    <button
                      className="btn btn-sm btn-ghost chat-options"
                      aria-label={'Options for ' + t.title}
                      popoverTarget={'options-' + t._id}
                      onClick={(e) => {
                        const rect = e.currentTarget.getBoundingClientRect()
                        const menu = e.currentTarget.nextElementSibling
                        menu.style.left = Math.max(8, rect.right - 164) + 'px'
                        const above =
                          innerHeight - rect.bottom < 196 &&
                          rect.top > innerHeight / 2
                        menu.style.top = above ? 'auto' : rect.bottom + 4 + 'px'
                        menu.style.bottom = above
                          ? innerHeight - rect.top + 4 + 'px'
                          : 'auto'
                        menu.style.maxHeight =
                          (above ? rect.top : innerHeight - rect.bottom) -
                          12 +
                          'px'
                      }}
                    >
                      •••
                    </button>
                    <div
                      popover="auto"
                      id={'options-' + t._id}
                      className="chat-pop"
                      onClick={(e) => e.currentTarget.hidePopover()}
                    >
                      <button
                        className="btn btn-ghost"
                        onClick={() =>
                          setPanel({
                            title: 'Rename chat',
                            action: 'Save',
                            initial: t.title,
                            submit: (title) => updateChat(t, { title }),
                          })
                        }
                      >
                        Rename
                      </button>
                      <button
                        className="btn btn-ghost"
                        onClick={() => updateChat(t, { pinned: !t.pinned })}
                      >
                        {t.pinned ? 'Unpin' : 'Pin'}
                      </button>
                      <button
                        className="btn btn-ghost"
                        onClick={() =>
                          setPanel({
                            title: 'Delete chat?',
                            action: 'Delete',
                            note:
                              '“' +
                              t.title +
                              '” and its files will be permanently deleted.',
                            submit: () => deleteChat(t),
                          })
                        }
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )
          })}
        </nav>
      </fieldset>
      {panel && (
        <Panel {...panel} disabled={disabled} cancel={() => setPanel(null)} />
      )}
      {tools &&
        createPortal(
          <fieldset className="files" disabled={disabled}>
            {' '}
            {c && (
              <label
                className="btn btn-ghost btn-sm"
                aria-label="Attach document"
              >
                ＋ Attach
                <input
                  className="sr-only"
                  type="file"
                  accept=".pdf,.docx,.txt,.csv,.xlsx"
                  onChange={(e) => {
                    const file = e.target.files[0]
                    e.target.value = ''
                    if (file)
                      act(async () => {
                        await api(
                          path +
                            '/documents?name=' +
                            encodeURIComponent(file.name),
                          'POST',
                          file,
                        )
                        await open(c._id)
                      })
                  }}
                />
              </label>
            )}
            {busy && <span className="loading loading-spinner loading-xs" />}
            {!!c?.files.length && (
              <>
                <button
                  className="btn btn-soft btn-sm"
                  onClick={() => change({ grounded: !c.grounded })}
                >
                  {c.grounded ? 'Document mode' : 'General mode'}
                </button>
                {c.files.map((f) => (
                  <button
                    className="btn btn-soft btn-sm"
                    key={f._id}
                    title="Remove document"
                    onClick={() =>
                      setPanel({
                        title: 'Remove document?',
                        action: 'Remove',
                        note:
                          f.name +
                          ' will be removed. Existing messages will stay.',
                        submit: () =>
                          act(async () => {
                            await api(path + '/documents/' + f._id, 'DELETE')
                            await open(c._id)
                          }),
                      })
                    }
                  >
                    {f.name} ×
                  </button>
                ))}
              </>
            )}
          </fieldset>,
          tools,
        )}
    </>
  )
}
export function Actions({ row, bot, s, i }) {
  const [editing, edit] = useState(false)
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
          onClick={() => edit(true)}
        >
          Edit
        </button>
      )}
      {editing && (
        <Panel
          title="Edit message"
          action="Regenerate"
          initial={row.content}
          note="Later messages will leave this thread."
          cancel={() => edit(false)}
          disabled={s.phase !== 'Ready' || s.indexing}
          submit={(q) => {
            bot.editTurn(row.turn)
            bot.set({ rows: s.rows.slice(0, i) })
            void bot.type(q)
          }}
        />
      )}
    </div>
  )
}
