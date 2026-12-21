# Judge input item-022

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-022.json. Use only this file and the rubric.

=== PR (as the reviewer saw it) ===
--PR Info--

Today's Date: 2026-12-05

Title: 'feature'

Branch: 'feature'

PR Description:
======
Update service code
======


The PR code diff:
======


## File: 'client/src/components/logger-view.tsx'

@@ -15,15 +15,16 @@ 
__new hunk__
15  import { Input } from "@/components/ui/input";
16  import { Button } from "@/components/ui/button";
17  import {
18    Select,
19    SelectContent,
20    SelectItem,
21    SelectTrigger,
22    SelectValue,
23  } from "@/components/ui/select";
24  import {
25    useTrafficLogStore,
26 +  subscribeToRpcStream,
27    type UiLogEvent,
28    type UiProtocol,
29  } from "@/stores/traffic-log-store";
30  import type { LoggingLevel } from "@modelcontextprotocol/sdk/types.js";

@@ -190,60 +191,16 @@ export function LoggerView({
__new hunk__
191      try {
192        await navigator.clipboard.writeText(JSON.stringify(logsText, null, 2));
193        toast.success("Logs copied to clipboard");
194      } catch {
195        toast.error("Failed to copy logs");
196      }
197    };
198  
199 +  // Subscribe to the singleton SSE connection for RPC traffic
200    useEffect(() => {
201 +    const unsubscribe = subscribeToRpcStream();
202 +    return unsubscribe;
203    }, []);
204  
205    // Combine and sort all items by timestamp (newest first)
206    const allItems = useMemo(() => {
__old hunk__
     try {
       await navigator.clipboard.writeText(JSON.stringify(logsText, null, 2));
       toast.success("Logs copied to clipboard");
     } catch {
       toast.error("Failed to copy logs");
     }
   };
 
   useEffect(() => {
-    let es: EventSource | null = null;
-    try {
-      const params = new URLSearchParams();
-      params.set("replay", "3");
-      // Add timestamp to ensure fresh connection
-      params.set("_t", Date.now().toString());
-      es = new EventSource(`/api/mcp/servers/rpc/stream?${params.toString()}`);
-      es.onmessage = (evt) => {
-        try {
-          const data = JSON.parse(evt.data) as {
-            type?: string;
-          } & RpcEventMessage;
-          if (!data || data.type !== "rpc") return;
-
-          const { serverId, direction, message, timestamp } = data;
-          const msg: any = message as any;
-          const method: string =
-            typeof msg?.method === "string"
-              ? msg.method
-              : msg?.result !== undefined
-                ? "result"
-                : msg?.error !== undefined
-                  ? "error"
-                  : "unknown";
-
-          useTrafficLogStore.getState().addMcpServerLog({
-            serverId: typeof serverId === "string" ? serverId : "unknown",
-            direction:
-              typeof direction === "string" ? direction.toUpperCase() : "",
-            method,
-            timestamp: timestamp ?? new Date().toISOString(),
-            payload: message,
-          });
-        } catch {}
-      };
-      es.onerror = () => {
-        try {
-          es?.close();
-        } catch {}
-      };
-    } catch {}
-
-    return () => {
-      try {
-        es?.close();
-      } catch {}
-    };
   }, []);
 
   // Combine and sort all items by timestamp (newest first)
   const allItems = useMemo(() => {


## File: 'client/src/stores/traffic-log-store.ts'

@@ -1,12 +1,13 @@ 
__new hunk__
1  /**
2   * Traffic Log Store - Captures all MCP traffic for debugging
3   *
4   * Includes:
5   * - MCP Apps / OpenAI Apps SDK traffic (iframe ↔ host messages)
6   * - MCP Server RPC traffic (client ↔ server messages)
7   *
8   * This is a singleton store - no provider required.
9 + * The SSE subscription is also a singleton to prevent duplicate connections.
10   */
11  
12  import { create } from "zustand";
13  

@@ -62,12 +63,84 @@ export const useTrafficLogStore = create<TrafficLogState>((set) => ({
__new hunk__
63      };
64      set((state) => ({
65        mcpServerItems: [newItem, ...state.mcpServerItems].slice(0, MAX_ITEMS),
66      }));
67    },
68    clear: () => set({ items: [], mcpServerItems: [] }),
69  }));
70  
71 +/**
72 + * Singleton SSE subscription for MCP server RPC traffic.
73 + * This ensures only one EventSource connection exists regardless of
74 + * how many LoggerView components are mounted.
75 + */
76 +let sseConnection: EventSource | null = null;
77 +let sseSubscriberCount = 0;
78 +
79 +export function subscribeToRpcStream(): () => void {
80 +  sseSubscriberCount++;
81 +
82 +  if (!sseConnection) {
83 +    const params = new URLSearchParams();
84 +    params.set("replay", "3");
85 +    params.set("_t", Date.now().toString());
86 +
87 +    sseConnection = new EventSource(
88 +      `/api/mcp/servers/rpc/stream?${params.toString()}`
89 +    );
90 +
91 +    sseConnection.onmessage = (evt) => {
92 +      try {
93 +        const data = JSON.parse(evt.data) as {
94 +          type?: string;
95 +          serverId?: string;
96 +          direction?: string;
97 +          message?: unknown;
98 +          timestamp?: string;
99 +        };
100 +        if (!data || data.type !== "rpc") return;
101 +
102 +        const { serverId, direction, message, timestamp } = data;
103 +        const msg = message as { method?: string; result?: unknown; error?: unknown };
104 +        const method: string =
105 +          typeof msg?.method === "string"
106 +            ? msg.method
107 +            : msg?.result !== undefined
108 +              ? "result"
109 +              : msg?.error !== undefined
110 +                ? "error"
111 +                : "unknown";
112 +
113 +        useTrafficLogStore.getState().addMcpServerLog({
114 +          serverId: typeof serverId === "string" ? serverId : "unknown",
115 +          direction: typeof direction === "string" ? direction.toUpperCase() : "",
116 +          method,
117 +          timestamp: timestamp ?? new Date().toISOString(),
118 +          payload: message,
119 +        });
120 +      } catch {
121 +        // Ignore parse errors
122 +      }
123 +    };
124 +
125 +    sseConnection.onerror = () => {
126 +      sseConnection?.close();
127 +      sseConnection = null;
128 +      sseSubscriberCount = 0; // Reset - old subscribers are effectively orphaned
129 +    };
130 +  }
131 +
132 +  // Return unsubscribe function
133 +  return () => {
134 +    sseSubscriberCount--;
135 +    if (sseSubscriberCount <= 0 && sseConnection) {
136 +      sseConnection.close();
137 +      sseConnection = null;
138 +      sseSubscriberCount = 0;
139 +    }
140 +  };
141 +}
142 +
143  /**
144   * Helper to extract method name from message based on protocol
145   */
146  export function extractMethod(message: unknown, protocol?: UiProtocol): string {


## File: 'server/index.ts'

@@ -1,4 +1,7 @@ 
__new hunk__
1 +import "./sentry";
2 +import * as Sentry from "@sentry/node";
3 +
4  import { serve } from "@hono/node-server";
5  import dotenv from "dotenv";
6  import fixPath from "fix-path";
7  import { Hono } from "hono";

@@ -277,11 +280,11 @@ 
__new hunk__
280  logBox(`http://${SERVER_HOSTNAME}:${displayPort}`, "🎵 MCPJam");
281  
282  // Start the Hono server
283  const server = serve({
284    fetch: app.fetch,
285    port: SERVER_PORT,
286 +  hostname: "0.0.0.0", // Bind to all interfaces for Docker
287  });
288  
289  // Handle graceful shutdown
290  process.on("SIGINT", async () => {
__old hunk__
 logBox(`http://${SERVER_HOSTNAME}:${displayPort}`, "🎵 MCPJam");
 
 // Start the Hono server
 const server = serve({
   fetch: app.fetch,
   port: SERVER_PORT,
-  hostname: "127.0.0.1",
 });
 
 // Handle graceful shutdown
 process.on("SIGINT", async () => {
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: server/index.ts
lines: 286
header: Network Exposure
content:
The server now binds to `0.0.0.0` unconditionally, not only in Docker. Anyone running it directly on a laptop or host makes its API, including the RPC traffic stream, reachable from other machines on the network, subject to firewall rules. Keep loopback as the default and have the Docker setup opt in explicitly, for example through an environment variable.

--- R02 ---
file: server/index.ts
lines: 355
header: Network Exposure
content:
The server now binds to `0.0.0.0` unconditionally instead of `127.0.0.1`. This applies to local, non-Docker runs too, so other hosts that can reach the machine can call its API, including the MCP server routes. Keep loopback as the default and have Docker opt in explicitly, for example through an environment variable set in the image.

--- R03 ---
file: client/src/stores/traffic-log-store.ts
lines: 125-129
header: Subscriber Count
content:
`onerror` resets `sseSubscriberCount` to 0, but the old subscribers' cleanup functions can still run and decrement it. If the stream errors, a new view then subscribes and opens a new connection, and an older view later unmounts, the count drops to 0 and closes the stream the new view is still using. Leaving the count unchanged on error keeps it matched to the mounted subscribers.

--- R04 ---
file: client/src/stores/traffic-log-store.ts
lines: 128
header: Subscriber Count
content:
`onerror` resets `sseSubscriberCount` to 0, but the earlier subscribers still hold their unsubscribe functions. If a new subscriber then opens a fresh connection and an old one unmounts, the count drops to 0 and closes the stream the new subscriber is still using. Do not reset the count on error, so each subscribe stays paired with its own unsubscribe.

--- R05 ---
file: client/src/stores/traffic-log-store.ts
lines: 125-129
header: Lost Reconnect
content:
Any SSE error, including a brief network drop or server restart, closes the shared `EventSource`, which disables its built-in reconnection. Mounted `LoggerView` components only subscribe once on mount, so they stop receiving RPC traffic until something subscribes again. Leave transient errors to the browser and discard the connection only when it is already `CLOSED`. Note that reconnecting with `replay=3` may repeat a few entries.

=== END OF REMARKS ===
