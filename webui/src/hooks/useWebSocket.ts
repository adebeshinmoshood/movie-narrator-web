import { useEffect, useRef, useCallback, useState } from "react"
import type { WsMessage } from "@/types"
import { getWsUrl } from "@/lib/api"

export function useWebSocket(taskId: string | null, onMessage: (msg: WsMessage) => void) {
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectCount = useRef(0)
  const reconnectTimer = useRef<number | null>(null)
  const shouldReconnect = useRef(false)
  const [connected, setConnected] = useState(false)

  const connect = useCallback(() => {
    if (!taskId || !shouldReconnect.current) return
    const ws = new WebSocket(getWsUrl(taskId))
    wsRef.current = ws

    ws.onopen = () => {
      setConnected(true)
      reconnectCount.current = 0
      ws.send(JSON.stringify({ action: "subscribe" }))
    }

    ws.onmessage = (e) => {
      try {
        const msg: WsMessage = JSON.parse(e.data)
        onMessage(msg)
      } catch {
        // Ignore malformed progress messages; REST polling remains available.
      }
    }

    ws.onclose = () => {
      setConnected(false)
      if (shouldReconnect.current && reconnectCount.current < 3) {
        reconnectCount.current++
        reconnectTimer.current = window.setTimeout(connect, 2000)
      }
    }

    ws.onerror = () => ws.close()
  }, [taskId, onMessage])

  useEffect(() => {
    shouldReconnect.current = Boolean(taskId)
    reconnectCount.current = 0
    connect()
    return () => {
      shouldReconnect.current = false
      if (reconnectTimer.current !== null) {
        window.clearTimeout(reconnectTimer.current)
        reconnectTimer.current = null
      }
      wsRef.current?.close()
      wsRef.current = null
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
