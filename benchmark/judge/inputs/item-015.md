# Judge input item-015

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-015.json. Use only this file and the rubric.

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


## File: 'packages/common/services/console-logger.service.ts'

@@ -546,13 +546,13 @@ export class ConsoleLogger implements LoggerService {
__new hunk__
546        value instanceof Set ||
547        value instanceof Error
548      ) {
549        return `${inspect(value, this.inspectOptions)}`;
550      }
551      return value;
552    }
553  
554 +  protected getContextAndMessagesToPrint(args: unknown[]) {
555      if (args?.length <= 1) {
556        return { messages: args, context: this.context };
557      }
558      const lastElement = args[args.length - 1];
__old hunk__
       value instanceof Set ||
       value instanceof Error
     ) {
       return `${inspect(value, this.inspectOptions)}`;
     }
     return value;
   }
 
-  private getContextAndMessagesToPrint(args: unknown[]) {
     if (args?.length <= 1) {
       return { messages: args, context: this.context };
     }
     const lastElement = args[args.length - 1];

@@ -561,13 +561,13 @@ export class ConsoleLogger implements LoggerService {
__new hunk__
561        return { messages: args, context: this.context };
562      }
563      return {
564        context: lastElement,
565        messages: args.slice(0, args.length - 1),
566      };
567    }
568  
569 +  protected getContextAndStackAndMessagesToPrint(args: unknown[]) {
570      if (args.length === 2) {
571        return this.isStackFormat(args[1])
572          ? {
573              messages: [args[0]],
__old hunk__
       return { messages: args, context: this.context };
     }
     return {
       context: lastElement,
       messages: args.slice(0, args.length - 1),
     };
   }
 
-  private getContextAndStackAndMessagesToPrint(args: unknown[]) {
     if (args.length === 2) {
       return this.isStackFormat(args[1])
         ? {
             messages: [args[0]],

@@ -589,13 +589,13 @@ export class ConsoleLogger implements LoggerService {
__new hunk__
589      }
590      return {
591        stack: lastElement,
592        messages: messages.slice(0, messages.length - 1),
593        context,
594      };
595    }
596  
597 +  protected isStackFormat(stack: unknown) {
598      if (!isString(stack) && !isUndefined(stack)) {
599        return false;
600      }
601  
__old hunk__
     }
     return {
       stack: lastElement,
       messages: messages.slice(0, messages.length - 1),
       context,
     };
   }
 
-  private isStackFormat(stack: unknown) {
     if (!isString(stack) && !isUndefined(stack)) {
       return false;
     }
 

@@ -602,8 +602,8 @@ export class ConsoleLogger implements LoggerService {
__new hunk__
602      return /^(.)+\n\s+at .+:\d+:\d+/.test(stack!);
603    }
604  
605 +  protected getColorByLogLevel(level: LogLevel) {
606      switch (level) {
607        case 'debug':
608          return clc.magentaBright;
609        case 'warn':
__old hunk__
     return /^(.)+\n\s+at .+:\d+:\d+/.test(stack!);
   }
 
-  private getColorByLogLevel(level: LogLevel) {
     switch (level) {
       case 'debug':
         return clc.magentaBright;
       case 'warn':


## File: 'packages/core/router/sse-stream.ts'

@@ -92,18 +92,15 @@ export class SseStream extends Transform {
__new hunk__
92      return super.pipe(destination, options);
93    }
94  
95    _transform(
96      message: MessageEvent,
97      encoding: string,
98      callback: (error?: Error | null, data?: any) => void,
99    ) {
100 +    let data = message.type ? `event: ${message.type}\n` : '';
101 +    data += message.id ? `id: ${message.id}\n` : '';
102 +    data += message.retry ? `retry: ${message.retry}\n` : '';
103      data += message.data ? toDataString(message.data) : '';
104      data += '\n';
105      this.push(data);
106      callback();
__old hunk__
     return super.pipe(destination, options);
   }
 
   _transform(
     message: MessageEvent,
     encoding: string,
     callback: (error?: Error | null, data?: any) => void,
   ) {
-    const sanitize = (val: string | number) =>
-      String(val).replace(/[\r\n]/g, '');
-
-    let data = message.type ? `event: ${sanitize(message.type)}\n` : '';
-    data += message.id ? `id: ${sanitize(message.id)}\n` : '';
-    data += message.retry ? `retry: ${sanitize(message.retry)}\n` : '';
     data += message.data ? toDataString(message.data) : '';
     data += '\n';
     this.push(data);
     callback();
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: packages/core/router/sse-stream.ts
lines: 100-102
header: SSE Injection
content:
The removal of `sanitize` means CR/LF characters in `message.type`, `message.id` or `message.retry` are now written straight into the stream. If any of these derives from user or external input, a value such as `x\n\ndata: forged` ends the current field or event, letting the sender inject arbitrary fields or whole fake events into what the client receives. Even accidental newlines would corrupt the framing.

--- R02 ---
file: packages/core/router/sse-stream.ts
lines: 100-102
header: SSE Injection
content:
The removal of `sanitize` means CR/LF characters in `message.type`, `message.id` or `message.retry` are now written straight into the event stream. If any of these derives from user input or external data, a value such as `"1\n\ndata: forged"` can end the current frame and inject arbitrary fields or whole events to the client. Even accidental newlines will corrupt the stream framing.

=== END OF REMARKS ===
