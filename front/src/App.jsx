import { useState, useEffect, useRef } from "react"

const API = "http://localhost:8000"

function App() {
  const [papers, setPapers] = useState([])
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState("")
  const [selectedPapers, setSelectedPapers] = useState([])
  const [uploading, setUploading] = useState(false)
  const [loading, setLoading] = useState(false)
  const [tagInput, setTagInput] = useState({})
  const [convId] = useState("session_" + Math.random().toString(36).substr(2, 9))
  const chatRef = useRef(null)

  useEffect(() => {
    fetchPapers()
  }, [])

  useEffect(() => {
    if (chatRef.current) {
      chatRef.current.scrollTop = chatRef.current.scrollHeight
    }
  }, [messages])

  async function fetchPapers() {
    try {
      const res = await fetch(`${API}/papers`)
      const data = await res.json()
      setPapers(data.papers)
    } catch (err) {
      console.error("failed to fetch papers:", err)
    }
  }

  async function handleUpload(e) {
    const files = e.target.files
    if (!files.length) return

    setUploading(true)
    const formData = new FormData()
    for (const file of files) {
      formData.append("files", file)
    }

    try {
      const res = await fetch(`${API}/upload`, { method: "POST", body: formData })
      const data = await res.json()
      await fetchPapers()
    } catch (err) {
      console.error("upload failed:", err)
    }
    setUploading(false)
    e.target.value = ""
  }

  async function handleSend() {
    if (!question.trim()) return

    const userMsg = { role: "user", content: question }
    setMessages(prev => [...prev, userMsg])
    setQuestion("")
    setLoading(true)

    try {
      const res = await fetch(`${API}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: question,
          conversation_id: convId,
          paper_ids: selectedPapers
        })
      })
      const data = await res.json()

      const botMsg = {
        role: "assistant",
        content: data.answer,
        sources: data.sources,
        route: data.route_used
      }
      setMessages(prev => [...prev, botMsg])
    } catch (err) {
      setMessages(prev => [...prev, { role: "assistant", content: "something went wrong, try again" }])
    }
    setLoading(false)
  }

  async function handleDelete(paperId) {
    try {
      await fetch(`${API}/papers/${paperId}`, { method: "DELETE" })
      await fetchPapers()
      setSelectedPapers(prev => prev.filter(id => id !== paperId))
    } catch (err) {
      console.error("delete failed:", err)
    }
  }

  async function handleTag(paperId) {
    const tag = tagInput[paperId]
    if (!tag?.trim()) return

    try {
      await fetch(`${API}/tags`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ paper_id: paperId, tag: tag.trim() })
      })
      setTagInput(prev => ({ ...prev, [paperId]: "" }))
      await fetchPapers()
    } catch (err) {
      console.error("tagging failed:", err)
    }
  }

  function togglePaper(paperId) {
    setSelectedPapers(prev =>
      prev.includes(paperId)
        ? prev.filter(id => id !== paperId)
        : [...prev, paperId]
    )
  }

  // dedupe sources by filename
  function uniqueSources(sources) {
    if (!sources) return []
    const seen = new Set()
    return sources.filter(s => {
      if (seen.has(s.filename)) return false
      seen.add(s.filename)
      return true
    })
  }

  return (
    <div style={{ display: "flex", height: "100vh", fontFamily: "'IBM Plex Sans', sans-serif", background: "#0a0a0a", color: "#e0e0e0" }}>

      {/* sidebar */}
      <div style={{
        width: "320px",
        borderRight: "1px solid #1a1a1a",
        padding: "24px 20px",
        overflowY: "auto",
        background: "#0f0f0f",
        display: "flex",
        flexDirection: "column",
        gap: "20px"
      }}>
        <h1 style={{ fontSize: "18px", fontWeight: 600, margin: 0, letterSpacing: "-0.02em" }}>
          research analyzer
        </h1>

        {/* upload */}
        <div>
          <label style={{
            display: "block",
            padding: "10px 16px",
            background: "#1a1a1a",
            border: "1px solid #2a2a2a",
            borderRadius: "8px",
            cursor: "pointer",
            textAlign: "center",
            fontSize: "13px",
            transition: "background 0.2s"
          }}>
            {uploading ? "uploading..." : "upload papers"}
            <input
              type="file"
              multiple
              accept=".pdf"
              onChange={handleUpload}
              style={{ display: "none" }}
              disabled={uploading}
            />
          </label>
        </div>

        {/* paper list */}
        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          <span style={{ fontSize: "11px", textTransform: "uppercase", letterSpacing: "0.08em", color: "#666" }}>
            papers ({papers.length})
          </span>

          {papers.length === 0 && (
            <span style={{ fontSize: "13px", color: "#444" }}>no papers yet</span>
          )}

          {papers.map(paper => (
            <div key={paper.id} style={{
              padding: "12px",
              background: selectedPapers.includes(paper.id) ? "#1a1a2e" : "#141414",
              border: selectedPapers.includes(paper.id) ? "1px solid #2a2a4e" : "1px solid #1a1a1a",
              borderRadius: "8px",
              fontSize: "13px",
              transition: "all 0.15s"
            }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start", gap: "8px" }}>
                <label style={{ cursor: "pointer", display: "flex", gap: "8px", flex: 1 }}>
                  <input
                    type="checkbox"
                    checked={selectedPapers.includes(paper.id)}
                    onChange={() => togglePaper(paper.id)}
                    style={{ marginTop: "2px" }}
                  />
                  <span style={{ wordBreak: "break-word", lineHeight: 1.4 }}>
                    {paper.title || paper.filename}
                  </span>
                </label>
                <button
                  onClick={() => handleDelete(paper.id)}
                  style={{
                    background: "none",
                    border: "none",
                    color: "#555",
                    cursor: "pointer",
                    fontSize: "16px",
                    padding: "0 4px",
                    lineHeight: 1
                  }}
                >×</button>
              </div>

              {/* tags */}
              {paper.tags?.length > 0 && (
                <div style={{ display: "flex", gap: "4px", flexWrap: "wrap", marginTop: "8px" }}>
                  {paper.tags.map(tag => (
                    <span key={tag} style={{
                      fontSize: "10px",
                      padding: "2px 8px",
                      background: "#1a2a1a",
                      border: "1px solid #2a3a2a",
                      borderRadius: "12px",
                      color: "#7a9a7a"
                    }}>{tag}</span>
                  ))}
                </div>
              )}

              {/* add tag input */}
              <div style={{ display: "flex", gap: "4px", marginTop: "8px" }}>
                <input
                  type="text"
                  placeholder="add tag..."
                  value={tagInput[paper.id] || ""}
                  onChange={e => setTagInput(prev => ({ ...prev, [paper.id]: e.target.value }))}
                  onKeyDown={e => e.key === "Enter" && handleTag(paper.id)}
                  style={{
                    flex: 1,
                    padding: "4px 8px",
                    background: "#0a0a0a",
                    border: "1px solid #222",
                    borderRadius: "4px",
                    color: "#ccc",
                    fontSize: "11px",
                    outline: "none"
                  }}
                />
                <button
                  onClick={() => handleTag(paper.id)}
                  style={{
                    padding: "4px 8px",
                    background: "#1a1a1a",
                    border: "1px solid #2a2a2a",
                    borderRadius: "4px",
                    color: "#888",
                    cursor: "pointer",
                    fontSize: "11px"
                  }}
                >+</button>
              </div>
            </div>
          ))}
        </div>

        {selectedPapers.length > 0 && (
          <span style={{ fontSize: "11px", color: "#555" }}>
            {selectedPapers.length} paper(s) selected — queries will focus on these
          </span>
        )}
      </div>

      {/* chat area */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>

        {/* messages */}
        <div ref={chatRef} style={{
          flex: 1,
          overflowY: "auto",
          padding: "32px",
          display: "flex",
          flexDirection: "column",
          gap: "20px"
        }}>
          {messages.length === 0 && (
            <div style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              height: "100%",
              color: "#333",
              fontSize: "14px",
              textAlign: "center",
              lineHeight: 1.6
            }}>
              upload papers and start asking questions<br />
              try "compare", "summarize", or "literature review" for different modes
            </div>
          )}

          {messages.map((msg, i) => (
            <div key={i} style={{
              maxWidth: "720px",
              width: "100%",
              alignSelf: msg.role === "user" ? "flex-end" : "flex-start"
            }}>
              <div style={{
                padding: "14px 18px",
                background: msg.role === "user" ? "#1a1a2e" : "#141414",
                border: msg.role === "user" ? "1px solid #2a2a4e" : "1px solid #1a1a1a",
                borderRadius: msg.role === "user" ? "16px 16px 4px 16px" : "16px 16px 16px 4px",
                fontSize: "14px",
                lineHeight: 1.7,
                whiteSpace: "pre-wrap"
              }}>
                {msg.content}
              </div>

              {/* sources and route badge */}
              {msg.sources && (
                <div style={{ marginTop: "6px", display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center" }}>
                  <span style={{
                    fontSize: "10px",
                    padding: "2px 8px",
                    background: "#1a1a2e",
                    border: "1px solid #2a2a4e",
                    borderRadius: "12px",
                    color: "#7a7aaa"
                  }}>
                    {msg.route}
                  </span>
                  {uniqueSources(msg.sources).map((s, j) => (
                    <span key={j} style={{
                      fontSize: "10px",
                      padding: "2px 8px",
                      background: "#1a1a1a",
                      border: "1px solid #222",
                      borderRadius: "12px",
                      color: "#666"
                    }}>
                      {s.filename} {s.page && `p.${s.page}`}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}

          {loading && (
            <div style={{
              padding: "14px 18px",
              background: "#141414",
              border: "1px solid #1a1a1a",
              borderRadius: "16px 16px 16px 4px",
              fontSize: "14px",
              color: "#555",
              maxWidth: "720px"
            }}>
              thinking...
            </div>
          )}
        </div>

        {/* input */}
        <div style={{
          padding: "16px 32px 24px",
          borderTop: "1px solid #1a1a1a"
        }}>
          <div style={{
            display: "flex",
            gap: "12px",
            maxWidth: "720px"
          }}>
            <input
              type="text"
              value={question}
              onChange={e => setQuestion(e.target.value)}
              onKeyDown={e => e.key === "Enter" && !loading && handleSend()}
              placeholder="ask about your papers..."
              disabled={loading}
              style={{
                flex: 1,
                padding: "12px 16px",
                background: "#141414",
                border: "1px solid #222",
                borderRadius: "12px",
                color: "#e0e0e0",
                fontSize: "14px",
                outline: "none",
                fontFamily: "inherit"
              }}
            />
            <button
              onClick={handleSend}
              disabled={loading || !question.trim()}
              style={{
                padding: "12px 24px",
                background: question.trim() ? "#1a1a2e" : "#141414",
                border: question.trim() ? "1px solid #2a2a4e" : "1px solid #1a1a1a",
                borderRadius: "12px",
                color: question.trim() ? "#aaaadd" : "#444",
                cursor: question.trim() ? "pointer" : "default",
                fontSize: "14px",
                fontFamily: "inherit",
                transition: "all 0.15s"
              }}
            >
              send
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default App
