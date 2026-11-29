import { mkdir, writeFile } from "node:fs/promises";
import type { IncomingMessage, ServerResponse } from "node:http";
import { join, resolve } from "node:path";
import type { Plugin, PreviewServer, ViteDevServer } from "vite";
import { createStudioOpsCatalog, StudioOpsError, type StudioOpsTodoStatus } from "./studioOpsCatalog.ts";

interface StudioOpsPluginOptions {
  opsRoot?: string;
}

function sendJson(response: ServerResponse, statusCode: number, value: unknown) {
  response.statusCode = statusCode;
  response.setHeader("Content-Type", "application/json; charset=utf-8");
  response.setHeader("Cache-Control", "no-store");
  response.end(JSON.stringify(value));
}

async function readJsonBody(request: IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  let totalBytes = 0;
  for await (const chunk of request) {
    const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    totalBytes += buffer.length;
    if (totalBytes > 64 * 1024) {
      throw new StudioOpsError("invalid_payload", "请求体过大。");
    }
    chunks.push(buffer);
  }
  const text = Buffer.concat(chunks).toString("utf8").trim();
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch {
    throw new StudioOpsError("invalid_payload", "请求体不是合法 JSON。");
  }
}

async function readBinaryBody(request: IncomingMessage, maxBytes: number): Promise<Buffer> {
  const chunks: Buffer[] = [];
  let totalBytes = 0;
  for await (const chunk of request) {
    const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    totalBytes += buffer.length;
    if (totalBytes > maxBytes) {
      throw new StudioOpsError("invalid_payload", "上传文件超过大小限制。");
    }
    chunks.push(buffer);
  }
  return Buffer.concat(chunks);
}

function attachStudioOpsMiddleware(server: ViteDevServer | PreviewServer, opsRoot: string) {
  const catalog = createStudioOpsCatalog(opsRoot);

  server.middlewares.use(async (request: IncomingMessage, response: ServerResponse, next: () => void) => {
    if (!request.url?.startsWith("/api/studio-ops/")) {
      next();
      return;
    }

    try {
      const url = new URL(request.url, "http://127.0.0.1");

      if (request.method === "GET" && url.pathname === "/api/studio-ops/status") {
        sendJson(response, 200, await catalog.getStatus());
        return;
      }

      if (request.method === "GET" && url.pathname === "/api/studio-ops/overview") {
        const includeDocs = url.searchParams.get("lite") !== "1";
        const includeAnalytics = url.searchParams.get("includeAnalytics") === "1";
        sendJson(response, 200, await catalog.getOverview({ includeDocs, includeAnalytics }));
        return;
      }

      if (request.method === "GET" && url.pathname === "/api/studio-ops/doc") {
        const docPath = url.searchParams.get("path") ?? "";
        sendJson(response, 200, await catalog.readDocument(docPath));
        return;
      }

      if (request.method === "GET" && url.pathname === "/api/studio-ops/decks") {
        sendJson(response, 200, await catalog.listDecks());
        return;
      }

      const deckMatch = url.pathname.match(/^\/api\/studio-ops\/decks\/([^/]+)$/);
      if (request.method === "GET" && deckMatch) {
        const deckId = decodeURIComponent(deckMatch[1]);
        sendJson(response, 200, await catalog.readDeck(deckId));
        return;
      }

      if ((request.method === "GET" || request.method === "HEAD") && url.pathname === "/api/studio-ops/asset") {
        const assetPath = url.searchParams.get("path") ?? "";
        const asset = await catalog.readAsset(assetPath);
        const etag = `W/"${asset.content.length}-${asset.updatedAt}"`;
        if (request.headers["if-none-match"] === etag) {
          response.statusCode = 304;
          response.setHeader("ETag", etag);
          response.setHeader("Cache-Control", "private, max-age=86400");
          response.end();
          return;
        }
        response.statusCode = 200;
        response.setHeader("Content-Type", asset.contentType);
        response.setHeader("ETag", etag);
        response.setHeader("Cache-Control", "private, max-age=86400");
        response.end(request.method === "HEAD" ? undefined : asset.content);
        return;
      }

      const avatarMatch = url.pathname.match(/^\/api\/studio-ops\/accounts\/([^/]+)\/avatar$/);
      if (request.method === "POST" && avatarMatch) {
        const accountId = decodeURIComponent(avatarMatch[1]);
        const contentType = typeof request.headers["content-type"] === "string" ? request.headers["content-type"] : "";
        const body = await readBinaryBody(request, 10 * 1024 * 1024);
        const result = await catalog.updateAccountAvatar(accountId, body, contentType);
        sendJson(response, 200, result);
        return;
      }

      const analyticsMatch = url.pathname.match(/^\/api\/studio-ops\/accounts\/([^/]+)\/analytics$/);
      if (request.method === "GET" && analyticsMatch) {
        const accountId = decodeURIComponent(analyticsMatch[1]);
        const analytics = await catalog.readAccountAnalytics(accountId);
        sendJson(response, 200, { analytics });
        return;
      }

      const todoMatch = url.pathname.match(/^\/api\/studio-ops\/todos\/([^/]+)$/);
      if (request.method === "PATCH" && todoMatch) {
        const todoId = decodeURIComponent(todoMatch[1]);
        const body = (await readJsonBody(request)) as { status?: StudioOpsTodoStatus };
        if (typeof body?.status !== "string") {
          throw new StudioOpsError("invalid_payload", "缺少 status 字段。");
        }
        const updated = await catalog.updateTodoStatus(todoId, body.status);
        sendJson(response, 200, { item: updated });
        return;
      }

      if (request.method === "POST" && url.pathname === "/api/studio-ops/render-output") {
        const dirSlug = url.searchParams.get("dir") ?? "";
        const fileName = url.searchParams.get("name") ?? "";
        if (!/^[a-z0-9-]+$/i.test(dirSlug) || !/^[a-z0-9_-]+\.(webm|mp4|png)$/i.test(fileName)) {
          throw new StudioOpsError("invalid_path", "渲染输出路径参数不合法。");
        }
        const body = await readBinaryBody(request, 160 * 1024 * 1024);
        const outDir = resolve(opsRoot, "content", dirSlug, "stingers");
        if (!outDir.startsWith(resolve(opsRoot, "content"))) {
          throw new StudioOpsError("invalid_path", "渲染输出路径越界。");
        }
        await mkdir(outDir, { recursive: true });
        const outPath = join(outDir, fileName);
        await writeFile(outPath, body);
        sendJson(response, 200, { ok: true, path: outPath, bytes: body.length });
        return;
      }

      sendJson(response, 404, { error: "接口不存在" });
    } catch (error) {
      if (error instanceof StudioOpsError) {
        const status =
          error.code === "doc_not_found" ||
          error.code === "deck_not_found" ||
          error.code === "asset_not_found" ||
          error.code === "account_not_found" ||
          error.code === "todo_not_found"
            ? 404
            : error.code === "ops_unavailable"
              ? 404
              : error.code === "invalid_payload" || error.code === "invalid_path"
                ? 400
                : 422;
        sendJson(response, status, { error: error.message, code: error.code });
        return;
      }
      sendJson(response, 500, { error: "读取运营管家数据失败", code: "STUDIO_OPS_FAILED" });
    }
  });
}

export function studioOpsPlugin(options: StudioOpsPluginOptions = {}): Plugin {
  const siteRoot = resolve(process.cwd());
  const opsRoot = resolve(siteRoot, options.opsRoot || "ops-workspace");
  return {
    name: "studio-ops",
    configureServer(server) {
      attachStudioOpsMiddleware(server, opsRoot);
    },
    configurePreviewServer(server) {
      attachStudioOpsMiddleware(server, opsRoot);
    },
  };
}
