"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import styles from "./chat.module.css";

const API_BASE = "http://localhost:8000";

const initialMessages = [
  {
    id: 1,
    from: "assistant",
    text: "Hi, I am Intellexa.ai, your AI assistant. Ask me anything to get started."
  }
];

function renderContent(text) {
  if (!text) return null;
  const parts = text.split(/```/);
  return parts.map((part, index) => {
    if (index % 2 === 1) {
      // Code block
      const firstNewLine = part.indexOf('\n');
      const language = firstNewLine > -1 ? part.substring(0, firstNewLine).trim() : '';
      const code = firstNewLine > -1 ? part.substring(firstNewLine + 1) : part;
      return (
        <pre key={index}>
          <div style={{ fontSize: '10px', color: 'rgba(255,255,255,0.4)', marginBottom: '4px' }}>{language}</div>
          <code>{code}</code>
        </pre>
      );
    }
    // Regular text
    return <span key={index} style={{ whiteSpace: 'pre-wrap' }}>{part}</span>;
  });
}

const BrainIcon = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" style={{ filter: 'drop-shadow(0 0 4px #FBB829)' }}>
    {/* Side-view profile of the brain */}
    <path
      d="M4 13C4 13 3 10 6 7C9 4 14 3 18 5C21 7 21 11 20 14C19 17 16 19 12 19C11 19 10 20 10 21C10 21 10 22 9 22C8 22 8 21 8 20C8 19 6 19 4 17C3 16 4 13 4 13Z"
      stroke="#f5f5dc"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    {/* Internal sulci / neural squiggles */}
    <path d="M8 8s2-1 5-1 5 1 5 1" stroke="#f5f5dc" strokeWidth="1" strokeLinecap="round" opacity="0.7" />
    <path d="M7 11s3-1 6-1 6 1 6 1" stroke="#f5f5dc" strokeWidth="1" strokeLinecap="round" opacity="0.7" />
    <path d="M6 14s3-1 6-1 6 1 6 1" stroke="#f5f5dc" strokeWidth="1" strokeLinecap="round" opacity="0.7" />
    <path d="M11 17s2-1 4-1" stroke="#f5f5dc" strokeWidth="1" strokeLinecap="round" opacity="0.7" />
    <path d="M12 5V7M15 4V6" stroke="#f5f5dc" strokeWidth="0.6" opacity="0.5" />
  </svg>
);

export default function Home() {
  const [showChat, setShowChat] = useState(false);
  const [messages, setMessages] = useState(initialMessages);
  const [input, setInput] = useState("");
  const [isThinking, setIsThinking] = useState(false);
  const [chatHistory, setChatHistory] = useState([]);
  const [currentChatId, setCurrentChatId] = useState(null);
  const listRef = useRef(null);
  const [showActions, setShowActions] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const recognitionRef = useRef(null);
  const [isRecording, setIsRecording] = useState(false);
  const streamRef = useRef(null);
  const recorderRef = useRef(null);
  const [showMicHelp, setShowMicHelp] = useState(false);
  const [isInsecure, setIsInsecure] = useState(false);
  const [symbols, setSymbols] = useState([]);

  // Initialize random symbols only on client to avoid hydration mismatch
  useEffect(() => {
    const syms = ['{ }', '/>', 'func', 'async', '=>'].map((s) => ({
      text: s,
      initialX: Math.random() * 1000 - 500,
      initialY: Math.random() * 1000 - 500,
      targetX1: Math.random() * 800 - 400,
      targetY1: Math.random() * 800 - 400,
      targetX2: Math.random() * 800 - 400,
      targetY2: Math.random() * 800 - 400,
    }));
    setSymbols(syms);
  }, []);

  // Fetch chat history on mount
  useEffect(() => {
    fetchHistory();
  }, []);

  async function fetchHistory() {
    try {
      const res = await fetch(`${API_BASE}/api/history`);
      const data = await res.json();
      setChatHistory(data);
    } catch (e) {
      console.error("Failed to fetch history", e);
    }
  }

  async function loadChat(chatId) {
    try {
      setIsThinking(true);
      const res = await fetch(`${API_BASE}/api/history/${chatId}`);
      const data = await res.json();
      setMessages(data.messages || []);
      setCurrentChatId(chatId);
    } catch (e) {
      console.error("Failed to load chat", e);
    } finally {
      setIsThinking(false);
    }
  }

  function startNewChat() {
    setMessages(initialMessages);
    setCurrentChatId(null);
  }

  function toggleActions() {
    setShowActions((prev) => !prev);
  }

  async function handleFileChange(event) {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;

    for (const file of files) {
      if (file.type === "application/pdf" || file.type.startsWith("image/")) {
        setIsThinking(true);
        const formData = new FormData();
        formData.append("file", file);

        try {
          const res = await fetch(`${API_BASE}/api/upload-document`, {
            method: "POST",
            body: formData,
          });
          const data = await res.json();

          const fileTypeLabel = file.type === "application/pdf" ? "PDF" : "Image";
          const userMsg = {
            id: Date.now(),
            from: "user",
            text: `Uploaded ${fileTypeLabel}: ${file.name}`,
            type: file.type.startsWith("image/") ? "image" : "text",
            url: file.type.startsWith("image/") ? URL.createObjectURL(file) : undefined
          };

          let currentMessages = [];
          setMessages(prev => {
            currentMessages = [...prev, userMsg];
            return currentMessages;
          });

          // After upload, trigger an analysis automatically
          const analysisPrompt = file.type === "application/pdf"
            ? `What is in the PDF ${file.name}?`
            : `Extract text and analyze this image: ${file.name}`;

          const response = await fetch(`${API_BASE}/api/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              chat_id: currentChatId,
              messages: [...currentMessages, { from: "user", text: analysisPrompt }],
            }),
          });
          const chatData = await response.json();
          if (chatData.chat_id) setCurrentChatId(chatData.chat_id);

          const replyText = chatData.text || chatData.content || (chatData.detail ? `Error: ${JSON.stringify(chatData.detail)}` : "I have processed the file, but no summary was returned.");

          const reply = {
            id: Date.now() + 1,
            from: "assistant",
            text: replyText,
          };
          setMessages(prev => [...prev, reply]);
          fetchHistory();
        } catch (e) {
          console.error(`${file.type} upload failed`, e);
        } finally {
          setIsThinking(false);
        }
      } else {
        const newMsg = {
          id: Date.now() + Math.random(),
          from: "user",
          text: file.name,
        };
        setMessages((prev) => [...prev, newMsg]);
      }
    }
    setShowActions(false);
  }

  async function sendPromptDirect(promptText, options = {}) {
    const userMessage = {
      id: Date.now(),
      from: "user",
      text: promptText
    };
    setMessages((previous) => [...previous, userMessage]);
    setIsThinking(true);
    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chat_id: currentChatId,
          messages: [...messages, userMessage],
        }),
      });
      const data = await response.json();
      if (data.chat_id) setCurrentChatId(data.chat_id);
      fetchHistory();
      let replyText = "";
      if (data.type === "image" && data.url) {
        replyText = data.text ?? "Generated image";
        const reply = {
          id: Date.now() + 1,
          from: "assistant",
          text: replyText,
          type: "image",
          url: data.url,
        };
        setMessages((previous) => [...previous, reply]);
      } else if (data.type === "tool_call") {
        replyText = `[System] Executing Tool: ${data.tool}\nParams: ${JSON.stringify(data.parameters, null, 2)}`;
        const reply = { id: Date.now() + 1, from: "assistant", text: replyText };
        setMessages((previous) => [...previous, reply]);
      } else {
        replyText = data.text ?? data.content ?? "";
        if (!replyText) replyText = "System: No response received.";
        const reply = { id: Date.now() + 1, from: "assistant", text: replyText };
        setMessages((previous) => [...previous, reply]);
      }
    } catch (e) {
      const errorReply = {
        id: Date.now() + 1,
        from: "assistant",
        text: "System Error: Unable to reach the AI backend."
      };
      setMessages((previous) => [...previous, errorReply]);
    } finally {
      setIsThinking(false);
      setShowActions(false);
    }
  }

  function createImageAction() {
    const p = input.trim() || window.prompt("Enter image prompt") || "";
    if (!p) return;
    const prefixed = p.toLowerCase().includes("image") ? p : `image: ${p}`;
    sendPromptDirect(prefixed);
  }

  function deepResearchAction() {
    const p = input.trim() || window.prompt("Enter research topic") || "";
    if (!p) return;
    const prefixed = p.toLowerCase().includes("search") ? p : `search: ${p}`;
    sendPromptDirect(prefixed);
  }

  function toggleListening() {
    if (isRecording) {
      try { recorderRef.current && recorderRef.current.stop(); } catch { }
      setIsRecording(false);
      return;
    }
    const recognition = (typeof window !== 'undefined' && (window.SpeechRecognition || window.webkitSpeechRecognition)) ? new (window.SpeechRecognition || window.webkitSpeechRecognition)() : null;
    if (recognition) {
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = 'en-US';
      recognitionRef.current = recognition;
    }

    let finalTranscript = "";
    if (recognition) {
      recognition.onresult = (event) => {
        let interimTranscript = "";
        for (let i = event.resultIndex; i < event.results.length; ++i) {
          if (event.results[i].isFinal) {
            finalTranscript += event.results[i][0].transcript;
          } else {
            interimTranscript += event.results[i][0].transcript;
          }
        }
        console.log("Current speech:", finalTranscript + interimTranscript);
      };
      recognition.onerror = (e) => {
        if (e.error === 'no-speech') {
          console.warn("Speech recognition: No speech detected.");
        } else {
          console.error("Speech recognition error:", e.error, e);
        }
      };
    }

    navigator.mediaDevices.getUserMedia({ audio: true }).then((stream) => {
      streamRef.current = stream;

      if (recognition) {
        try {
          recognition.start();
        } catch (err) {
          console.warn("Recognition start failed (likely already running):", err);
        }
      }

      const mime = "audio/webm";
      const rec = new MediaRecorder(stream, { mimeType: mime });
      recorderRef.current = rec;
      const chunks = [];
      rec.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data); };
      rec.onstop = async () => {
        console.log("Recording stopped. Processing...");
        if (recognitionRef.current) {
          try { recognitionRef.current.stop(); } catch (e) { }
        }

        // Brief wait to allow recognition.onresult to finish final processing
        await new Promise(r => setTimeout(r, 400));

        const blob = new Blob(chunks, { type: mime });
        const form = new FormData();
        form.append("audio", blob, "voice.webm");
        if (currentChatId) form.append("chat_id", currentChatId);

        // Add user message to UI immediately for better feedback
        const tempUserMsg = { id: Date.now(), from: "user", text: finalTranscript || "[Processing voice...]" };
        setMessages(prev => [...prev, tempUserMsg]);

        if (finalTranscript) {
          console.log("Sending transcript:", finalTranscript);
          form.append("transcript", finalTranscript);
        }

        setIsThinking(true);
        try {
          const res = await fetch(`${API_BASE}/api/voice`, { method: "POST", body: form });
          const data = await res.json();
          console.log("Voice Response:", data);

          if (data.chat_id) setCurrentChatId(data.chat_id);
          fetchHistory();

          // Update the temp message with final transcript from server if server-side transcription worked
          if (data.transcript) {
            setMessages(prev => prev.map(m => m.id === tempUserMsg.id ? { ...m, text: data.transcript } : m));
          }

          if (data.type === "audio" && data.url) {
            const reply = { id: Date.now() + 1, from: "assistant", text: data.text || "Reply", type: "audio", url: data.url };
            setMessages((prev) => [...prev, reply]);
            const playUrl = data.url.startsWith('http') ? data.url : `${API_BASE}${data.url}`;
            const audio = new Audio(playUrl);
            audio.play().catch((err) => console.error("Playback error:", err));
          } else {
            const reply = { id: Date.now() + 1, from: "assistant", text: data.text ?? data.content ?? "" };
            setMessages((prev) => [...prev, reply]);
          }
        } catch (e) {
          console.error("Voice API Error:", e);
          const errorReply = { id: Date.now() + 1, from: "assistant", text: "Voice pipeline error." };
          setMessages((prev) => [...prev, errorReply]);
        } finally {
          setIsThinking(false);
          setIsRecording(false);
          stream.getTracks().forEach((t) => t.stop());
        }
      };
      rec.start();
      setIsRecording(true);
    }).catch(() => {
      setShowMicHelp(true);
    });
  }

  async function requestMicPermission() {
    try {
      setShowMicHelp(false);
      await navigator.mediaDevices.getUserMedia({ audio: true });
      // If resolved, start recording immediately
      toggleListening();
    } catch {
      setShowMicHelp(true);
    }
  }

  async function checkMicPermission() {
    try {
      if (!navigator.permissions) { setShowMicHelp(true); return; }
      const status = await navigator.permissions.query({ name: "microphone" });
      if (status.state === "denied") setShowMicHelp(true);
      status.onchange = () => {
        if (status.state === "granted") setShowMicHelp(false);
      };
    } catch {
      setShowMicHelp(true);
    }
  }

  function openSiteSettings() {
    try {
      const origin = window.location.origin;
      const ua = navigator.userAgent.toLowerCase();
      let base = "chrome://settings/content/siteDetails?site=";
      if (ua.includes("edg/")) base = "edge://settings/content/siteDetails?site=";
      window.open(`${base}${encodeURIComponent(origin)}`, "_blank");
    } catch { }
  }

  useEffect(() => { checkMicPermission(); }, []);
  useEffect(() => {
    try {
      const isSecure = window.location.protocol === "https:" || window.location.hostname === "localhost";
      setIsInsecure(!isSecure);
    } catch { }
  }, []);

  useEffect(() => {
    if (!listRef.current) return;
    listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [messages, isThinking]);

  async function handleSubmit(event) {
    event.preventDefault();
    const trimmed = input.trim();
    if (!trimmed) return;

    const userMessage = {
      id: Date.now(),
      from: "user",
      text: trimmed
    };

    setMessages((previous) => [...previous, userMessage]);
    setInput("");
    setIsThinking(true);

    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          chat_id: currentChatId,
          messages: [...messages, userMessage],
        }),
      });

      const data = await response.json();

      // Update current chat ID if it's a new chat
      if (data.chat_id) {
        setCurrentChatId(data.chat_id);
      }

      // Refresh history to show new chat or update timestamp
      fetchHistory();

      let replyText = "";
      if (data.type === "tool_call") {
        replyText = `[System] Executing Tool: ${data.tool}\nParams: ${JSON.stringify(data.parameters, null, 2)}`;
      } else if (data.type === "image" && data.url) {
        replyText = data.text ?? "Generated image";
      } else {
        replyText = data.text ?? data.content ?? "";
      }
      if (!replyText) {
        replyText = "System: No response received.";
      }

      const reply = (data.type === "image" && data.url)
        ? {
          id: Date.now() + 1,
          from: "assistant",
          text: replyText,
          type: "image",
          url: data.url,
        }
        : {
          id: Date.now() + 1,
          from: "assistant",
          text: replyText,
        };

      setMessages((previous) => [...previous, reply]);
    } catch (error) {
      console.error("Chat Error:", error);
      const errorReply = {
        id: Date.now() + 1,
        from: "assistant",
        text: "System Error: Unable to reach the AI backend.",
      };
      setMessages((previous) => [...previous, errorReply]);
    } finally {
      setIsThinking(false);
    }
  }

  if (!showChat) {
    return (
      <div className={styles.landingPage}>
        <div className={styles.background}>
          <motion.div
            className={`${styles.glow} ${styles.glowPrimary}`}
            animate={{ x: [0, 50, 0], y: [0, 30, 0] }}
            transition={{ duration: 10, repeat: Infinity }}
          />
          <motion.div
            className={`${styles.glow} ${styles.glowSecondary}`}
            animate={{ x: [0, -50, 0], y: [0, -30, 0] }}
            transition={{ duration: 12, repeat: Infinity }}
          />
        </div>

        <motion.div
          className={styles.hero}
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8 }}
        >
          <motion.div
            className={styles.pill}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.4 }}
            style={{ margin: '0 auto 24px' }}
          >
            <BrainIcon /> Intellexa Next-Gen AI
          </motion.div>
          <h1>The Future of Intelligence, Today.</h1>
          <p>Intellexa is your high-performance AI companion, built for developers, creators, and visionaries.</p>

          <motion.button
            className={styles.ctaButton}
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            onClick={() => setShowChat(true)}
          >
            Enter the Lab
          </motion.button>

          <motion.div
            className={styles.featureGrid}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.6 }}
          >
            {[
              { title: "Expert Code Gen", desc: "Clean, optimized code in any language." },
              { title: "Smart Analysis", desc: "Summarize and extract insights from documents." },
              { title: "Real-time Debug", desc: "Solving complex errors in seconds." },
              { title: "Multimodal Power", desc: "Voice, images, and vision in one seamless experience." }
            ].map((f, i) => (
              <div key={i} className={styles.featureCard}>
                <h3>{f.title}</h3>
                <p>{f.desc}</p>
              </div>
            ))}
          </motion.div>
        </motion.div>

        <div className={styles.floatingSymbols}>
          {symbols.map((s, i) => (
            <motion.div
              key={i}
              className={styles.symbol}
              initial={{ opacity: 0, x: s.initialX, y: s.initialY }}
              animate={{
                x: [s.targetX1, s.targetX2],
                y: [s.targetY1, s.targetY2],
                opacity: [0.1, 0.2, 0.1]
              }}
              transition={{ duration: 20 + i * 5, repeat: Infinity }}
              style={{ fontSize: '24px' }}
            >
              {s.text}
            </motion.div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <div className={styles.background}>
        <motion.div
          className={`${styles.glow} ${styles.glowPrimary}`}
          initial={{ x: -200, y: -120, opacity: 0.4 }}
          animate={{ x: 40, y: 0, opacity: 0.9 }}
          transition={{
            duration: 10,
            repeat: Infinity,
            repeatType: "reverse",
            ease: "easeInOut"
          }}
        />
        <motion.div
          className={`${styles.glow} ${styles.glowSecondary}`}
          initial={{ x: 180, y: 120, opacity: 0.4 }}
          animate={{ x: -40, y: 40, opacity: 0.9 }}
          transition={{
            duration: 12,
            repeat: Infinity,
            repeatType: "reverse",
            ease: "easeInOut"
          }}
        />
        <motion.div
          className={styles.grid}
          initial={{ opacity: 0 }}
          animate={{ opacity: 0.65 }}
          transition={{ duration: 2.4, ease: "easeOut" }}
        />
      </div>

      <main className={styles.shell}>
        <header className={styles.header}>
          <div className={styles.headerTitle}>
            <span className={styles.pill}><BrainIcon /> Intellexa.ai</span>
            <h1>What&apos;s on the agenda today?</h1>
            <p>Ask anything and turn ideas into actions in one place.</p>
          </div>
          <div className={styles.headerStatus}>
            <span className={styles.statusDot} />
            <span className={styles.statusLabel}>
              {isThinking ? "Thinking" : "Online"}
            </span>
          </div>
        </header>

        <section className={styles.chatSection}>
          <div className={styles.chatSidebar}>
            <div className={styles.sidebarLabel}>Your chats</div>

            <button
              onClick={startNewChat}
              className={styles.newChatButton}
              style={{
                width: '100%',
                padding: '10px',
                marginBottom: '10px',
                borderRadius: '8px',
                border: '1px solid rgba(255,255,255,0.1)',
                background: 'rgba(255,255,255,0.05)',
                color: '#fff',
                cursor: 'pointer'
              }}
            >
              + New Chat
            </button>

            <div className={styles.sidebarCard} style={{ maxHeight: 'calc(100vh - 200px)', overflowY: 'auto' }}>
              {chatHistory.map((chat) => (
                <div
                  key={chat.id}
                  className={styles.sidebarChip}
                  onClick={() => loadChat(chat.id)}
                  style={{
                    cursor: 'pointer',
                    background: currentChatId === chat.id ? 'rgba(255,255,255,0.1)' : 'transparent',
                    border: currentChatId === chat.id ? '1px solid rgba(255,255,255,0.2)' : '1px solid transparent'
                  }}
                >
                  {chat.title}
                </div>
              ))}
            </div>
          </div>

          <div className={styles.chatPanel}>
            {isInsecure && (
              <div style={{ marginBottom: 8, padding: 10, border: '1px solid rgba(255,255,255,0.2)', borderRadius: 8, color: '#fff', background: 'rgba(255,0,0,0.12)' }}>
                <div style={{ fontWeight: 600, marginBottom: 6 }}>Connection is not secure</div>
                <div style={{ fontSize: 13, opacity: 0.9 }}>
                  Microphone requires HTTPS or localhost. Open Site settings to allow microphone, or switch to https://localhost using a dev certificate.
                </div>
                <div style={{ marginTop: 10, display: 'flex', gap: 8 }}>
                  <button
                    type="button"
                    onClick={openSiteSettings}
                    style={{ padding: '6px 10px', borderRadius: 6, border: '1px solid rgba(255,255,255,0.2)', background: 'rgba(255,255,255,0.08)', color: '#fff', cursor: 'pointer' }}
                  >
                    Open Site Settings
                  </button>
                </div>
              </div>
            )}
            <div ref={listRef} className={styles.messages}>
              <AnimatePresence initial={false}>
                {messages.map((message) => (
                  <motion.div
                    key={message.id}
                    className={
                      message.from === "user"
                        ? `${styles.messageRow} ${styles.messageRowUser}`
                        : `${styles.messageRow} ${styles.messageRowAssistant}`
                    }
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -8 }}
                    transition={{ duration: 0.18 }}
                  >
                    <div
                      className={
                        message.from === "user"
                          ? `${styles.messageBubble} ${styles.messageBubbleUser}`
                          : `${styles.messageBubble} ${styles.messageBubbleAssistant}`
                      }
                    >
                      {message.type === "image" && message.url ? (
                        <img
                          src={message.url.startsWith('blob:') ? message.url : `${API_BASE}${message.url}`}
                          alt={message.text || "image"}
                          style={{ maxWidth: '100%', borderRadius: '8px' }}
                        />
                      ) : message.type === "audio" && message.url ? (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <span className={styles.messageText} style={{ opacity: 0.85 }}>{message.text || "Audio reply"}</span>
                          <audio controls src={`${API_BASE}${message.url}`} style={{ height: 28 }} />
                        </div>
                      ) : (
                        <span className={styles.messageText}>
                          {renderContent(message.text || "")}
                        </span>
                      )}
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>

              {isThinking && (
                <div
                  className={`${styles.messageRow} ${styles.messageRowAssistant}`}
                >
                  <div
                    className={`${styles.messageBubble} ${styles.messageBubbleAssistant}`}
                  >
                    <div className={styles.typingDots}>
                      <span />
                      <span />
                      <span />
                    </div>
                  </div>
                </div>
              )}
            </div>

            <form className={styles.inputRow} onSubmit={handleSubmit} style={{ position: 'relative' }}>
              <button
                type="button"
                onClick={toggleActions}
                style={{
                  marginRight: '8px',
                  width: 36,
                  height: 36,
                  borderRadius: 18,
                  border: '1px solid rgba(255,255,255,0.1)',
                  background: 'rgba(255,255,255,0.06)',
                  color: '#fff',
                  cursor: 'pointer'
                }}
              >+</button>
              <input
                className={styles.input}
                placeholder="Ask anything. For example: “Summarize today’s support tickets.”"
                value={input}
                onChange={(event) => setInput(event.target.value)}
                disabled={isThinking}
              />
              <button
                type="button"
                onClick={toggleListening}
                style={{
                  marginLeft: '8px',
                  width: 36,
                  height: 36,
                  borderRadius: 18,
                  border: '1px solid rgba(255,255,255,0.1)',
                  background: isRecording ? 'rgba(0,200,120,0.5)' : 'rgba(255,255,255,0.06)',
                  color: '#fff',
                  cursor: 'pointer'
                }}
              >🎙️</button>
              <motion.button
                type="submit"
                className={styles.sendButton}
                whileTap={{ scale: 0.96 }}
                disabled={isThinking || !input.trim()}
              >
                <span>Send</span>
              </motion.button>
              {showActions && (
                <div
                  style={{
                    position: 'absolute',
                    bottom: 48,
                    left: 0,
                    background: 'rgba(20,20,24,0.95)',
                    border: '1px solid rgba(255,255,255,0.1)',
                    borderRadius: 8,
                    padding: 8,
                    width: 240,
                    zIndex: 50
                  }}
                >
                  <label
                    style={{ display: 'block', padding: '8px', cursor: 'pointer', color: '#fff' }}
                  >
                    Add photos & files
                    <input type="file" multiple style={{ display: 'none' }} onChange={handleFileChange} />
                  </label>
                  <div
                    style={{ padding: '8px', cursor: 'pointer', color: '#fff' }}
                    onClick={createImageAction}
                  >
                    Create image
                  </div>
                  <div
                    style={{ padding: '8px', cursor: 'pointer', color: '#fff' }}
                    onClick={deepResearchAction}
                  >
                    Deep research
                  </div>
                </div>
              )}
              {showMicHelp && (
                <div
                  style={{
                    position: 'absolute',
                    bottom: 48,
                    right: 0,
                    background: 'rgba(20,20,24,0.95)',
                    border: '1px solid rgba(255,255,255,0.1)',
                    borderRadius: 8,
                    padding: 12,
                    width: 360,
                    zIndex: 60,
                    color: '#fff'
                  }}
                >
                  <div style={{ fontWeight: 600, marginBottom: 6 }}>Enable Microphone</div>
                  <div style={{ fontSize: 13, opacity: 0.9 }}>
                    - Click the lock icon in the browser address bar<br />
                    - Open Site settings<br />
                    - Set Microphone to Allow for http://localhost:3000<br />
                    - Then return and press the mic again
                  </div>
                  <div style={{ marginTop: 10, display: 'flex', gap: 8 }}>
                    <button
                      type="button"
                      onClick={requestMicPermission}
                      style={{
                        padding: '6px 10px',
                        borderRadius: 6,
                        border: '1px solid rgba(255,255,255,0.2)',
                        background: 'rgba(255,255,255,0.08)',
                        color: '#fff',
                        cursor: 'pointer'
                      }}
                    >
                      Try Again
                    </button>
                    <button
                      type="button"
                      onClick={openSiteSettings}
                      style={{
                        padding: '6px 10px',
                        borderRadius: 6,
                        border: '1px solid rgba(255,255,255,0.2)',
                        background: 'rgba(255,255,255,0.08)',
                        color: '#fff',
                        cursor: 'pointer'
                      }}
                    >
                      Open Site Settings
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowMicHelp(false)}
                      style={{
                        padding: '6px 10px',
                        borderRadius: 6,
                        border: '1px solid rgba(255,255,255,0.2)',
                        background: 'rgba(255,255,255,0.08)',
                        color: '#fff',
                        cursor: 'pointer'
                      }}
                    >
                      Close
                    </button>
                  </div>
                </div>
              )}
            </form>
          </div>
        </section>
      </main>
    </div>
  );
}
