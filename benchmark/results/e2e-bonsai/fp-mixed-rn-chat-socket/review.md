## PR Reviewer Guide 🔍

Here are some key observations to aid the review process:

### ⏱️ Estimated effort to review: 3 🔵🔵🔵⚪⚪

### 🧪 PR contains tests

### 🔒 No security concerns identified

### ⚡ Recommended focus areas for review

#### 
**Stale socket handler**

The unsubscribe function returned by chatSocket.on() is never captured or called in a cleanup. When roomId changes, the old handler (with the old roomId in its closure) remains registered on the shared socket. Subsequent messages for the old room will still be merged into the current message list, causing messages from the wrong room to appear in the UI.

**Suggested fix**

```text
useEffect(() => {
  const unsubscribe = chatSocket.on((message) => {
    if (message.roomId === roomId) {
      setMessages((previous) => mergeMessages(previous, [message]))
    }
  })
  return unsubscribe
}, [roomId])
```



