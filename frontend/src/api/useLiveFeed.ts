import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { LiveEvent } from "./types";

export type ConnectionState = "connecting" | "live" | "offline";

const RETRY_MS = [1000, 2000, 5000, 10000];

/**
 * Subscribes to the backend's /ws stream and reconnects with backoff.
 * `onEvent` may change between renders; the socket is not recreated for it.
 */
export function useLiveFeed(onEvent: (event: LiveEvent) => void): ConnectionState {
  const [state, setState] = useState<ConnectionState>("connecting");
  const handler = useRef(onEvent);
  useLayoutEffect(() => {
    handler.current = onEvent;
  });

  useEffect(() => {
    let socket: WebSocket | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    let closed = false;

    const connect = () => {
      const protocol = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${protocol}://${location.host}/ws`);
      socket.onopen = () => {
        attempt = 0;
        setState("live");
      };
      socket.onmessage = (message: MessageEvent<string>) => {
        handler.current(JSON.parse(message.data) as LiveEvent);
      };
      socket.onclose = () => {
        if (closed) return;
        setState("offline");
        timer = setTimeout(connect, RETRY_MS[Math.min(attempt++, RETRY_MS.length - 1)]);
      };
    };

    connect();
    return () => {
      closed = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, []);

  return state;
}
