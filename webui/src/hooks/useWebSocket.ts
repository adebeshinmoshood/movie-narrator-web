import { useEffect, useRef, useCallback, useState } from "react"
import type { WsMessage } from "@/types"
import { getWsUrl } from "@/lib/api"

const RECONNECT_DELAY_MS = 2000

export function useWebSocket(taskId: string | null, onMessage: (msg: WsMessage) => void) {
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimer = useRef<number | null>(null)
  const shouldReconnect = useRef(false)
  const [connected, setConnected] = useState(false)

  const connect = useCallback(() => {
    if (!taskId || !shouldReconnect.current) return

    // Do not create a second socket while one is already connecting/open.
    const current = wsRef.current
    if (current && (
      current.readyState === WebSocket.CONNECTING ||
      current.readyState === WebSocket.OPEN
    )) return

    let ws: WebSocket
    try {
      ws = new WebSocket(getWsUrl(taskId))
    } catch {
      setConnected(false)
      if (shouldReconnect.current) {
        reconnectTimer.current = window.setTimeout(() => {
          reconnectTimer.current = null
          connect()
        }, RECONNECT_DELAY_MS)
      }
      return
    }
    wsRef.current = ws

    ws.onopen = () => {
      if (wsRef.current !== ws) return
      setConnected(true)
      ws.send(JSON.stringify({ action: "subscribe" }))
    }

    ws.onmessage = (e) => {
      if (wsRef.current !== ws) return
      try {
        const msg: WsMessage = JSON.parse(e.data)
        onMessage(msg)
      } catch {
        // Ignore malformed progress messages; REST polling remains available.
      }
    }

    ws.onclose = () => {
      if (wsRef.current !== ws) return
      wsRef.current = null
      setConnected(false)
      // Keep reconnecting for the lifetime of the active task. REST polling
      // remains a fallback, but must not permanently replace live streaming.
      if (shouldReconnect.current && reconnectTimer.current === null) {
        reconnectTimer.current = window.setTimeout(() => {
          reconnectTimer.current = null
          connect()
        }, RECONNECT_DELAY_MS)
      }
    }

    ws.onerror = () => {
      if (wsRef.current === ws) ws.close()
    }
  }, [taskId, onMessage])

  useEffect(() => {
    shouldReconnect.current = Boolean(taskId)
    setConnected(false)
    if (reconnectTimer.current !== null) {
      window.clearTimeout(reconnectTimer.current)
      reconnectTimer.current = null
    }
    connect()

    return () => {
      shouldReconnect.current = false
      if (reconnectTimer.current !== null) {
        window.clearTimeout(reconnectTimer.current)
        reconnectTimer.current = null
      }
      const ws = wsRef.current
      wsRef.current = null
      ws?.close()
      setConnected(false)
    }
  }, [connect, taskId])

  const sendCancel = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: "cancel" }))
    }
  }, [])

  return { connected, sendCancel }
}
