import { mkdir, mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { createStudioOpsCatalog, StudioOpsError } from "./studioOpsCatalog.ts";

const tempDirs: string[] = [];

async function makeTempDir() {
  const dir = await mkdtemp(join(tmpdir(), "studio-ops-test-"));
  tempDirs.push(dir);
  return dir;
}

afterEach(async () => {
  await Promise.all(tempDirs.splice(0).map((dir) => rm(dir, { recursive: true, force: true })));
});

describe("studioOpsCatalog", () => {
  it("reports unavailable when ops-workspace does not exist or only contains ignored files", async () => {
    const dir = await makeTempDir();
    const missing = createStudioOpsCatalog(join(dir, "missing"));
    expect(await missing.getStatus()).toEqual({ available: false });
    expect((await missing.getOverview()).available).toBe(false);

    const emptyRoot = join(dir, "empty");
    await mkdir(emptyRoot);
    await writeFile(join(emptyRoot, ".gitkeep"), "", "utf8");
    await writeFile(join(emptyRoot, ".DS_Store"), "", "utf8");

    const emptyCatalog = createStudioOpsCatalog(emptyRoot);
    expect(await emptyCatalog.getStatus()).toEqual({ available: false });
    expect((await emptyCatalog.getOverview()).available).toBe(false);
  });

  it("loads arbitrary dynamic projects, accounts, metrics, todos, and markdown docs", async () => {
    const root = await makeTempDir();
    await mkdir(join(root, "projects"), { recursive: true });
    await mkdir(join(root, "accounts"), { recursive: true });

    await writeFile(
      join(root, "state.json"),
      JSON.stringify({
        schemaVersion: 1,
        studioName: "测试工作台",
        focusSummary: "先跑通单平台再扩矩阵",
        updatedAt: "2026-11-27T10:00:00Z",
        metrics: [{ id: "credits", label: "本月剩余额度", value: "10,000", dueDate: "2026-12-19", tone: "warning" }],
        projects: [
          { id: "p1", name: "剧一", stage: "审核中", summary: "等意见", platforms: ["红果"] },
          { id: "p2", name: "剧二", stage: "筹备中", summary: "定大纲" },
          { id: "p3", name: "剧三", stage: "概念", summary: "储备题材" },
        ],
        accounts: [
          {
            id: "a1",
            name: "主号",
            role: "教程IP",
            status: "清理中",
            platforms: ["抖音", "小红书"],
            summary: "一人剧组主号简介",
            positioning: "一人剧组",
            currentStatus: ["当前 53 粉"],
            problems: ["标签分裂"],
            nextPlans: ["分批隐藏旧帖"],
          },
        ],
      }),
      "utf8",
    );
    await writeFile(
      join(root, "todos.json"),
      JSON.stringify({
        schemaVersion: 1,
        updatedAt: "2026-11-27T10:00:00Z",
        items: [
          {
            id: "t1",
            title: "隐藏旧帖",
            docPath: "projects/p1.md",
            category: "账号运营",
            color: "amber",
            bucket: "now",
            status: "todo",
            timeSlot: "fragment",
            workspaceProjectId: "example-drama",
          },
          { id: "t2", title: "等红果审核", category: "平台审核", color: "rose", bucket: "waiting", status: "in_progress" },
        ],
      }),
      "utf8",
    );
    await writeFile(join(root, "roadmap.md"), "# 中长期规划\n\n内容", "utf8");
    await writeFile(join(root, "projects", "p1.md"), "# 剧一档案\n\n详情", "utf8");
    await writeFile(join(root, "accounts", "benchmarks.md"), "# 对标拆解\n\n笔记", "utf8");

    const catalog = createStudioOpsCatalog(root);
    expect(await catalog.getStatus()).toEqual({ available: true });

    const overview = await catalog.getOverview();
    expect(overview.available).toBe(true);
    expect(overview.state.projects).toHaveLength(3);
    expect(overview.state.accounts).toHaveLength(1);
    expect(overview.state.accounts[0]).toMatchObject({
      summary: "一人剧组主号简介",
      currentStatus: ["当前 53 粉"],
      problems: ["标签分裂"],
      nextPlans: ["分批隐藏旧帖"],
    });
    expect(overview.todos.items).toHaveLength(2);
    expect(overview.todos.items[0]).toMatchObject({
      docPath: "projects/p1.md",
      category: "账号运营",
      color: "amber",
      workspaceProjectId: "example-drama",
    });
    expect(overview.documents.map((doc) => doc.path)).toEqual(["accounts/benchmarks.md", "projects/p1.md", "roadmap.md"]);

    const doc = await catalog.readDocument("projects/p1.md");
    expect(doc.title).toBe("剧一档案");
    expect(doc.category).toBe("项目档案");
    expect(doc.content).toContain("详情");
  });

  it("updates todo status atomically in todos.json", async () => {
    const root = await makeTempDir();
    await writeFile(
      join(root, "todos.json"),
      JSON.stringify({
        schemaVersion: 1,
        updatedAt: "2026-11-27T10:00:00Z",
        items: [{ id: "t1", title: "做对标调研", docPath: "research/plan.md", bucket: "decide", status: "todo" }],
      }),
      "utf8",
    );

    const catalog = createStudioOpsCatalog(root);
    const done = await catalog.updateTodoStatus("t1", "done");
    expect(done.status).toBe("done");
    expect(done.docPath).toBe("research/plan.md");
    expect(done.completedAt).toBeTruthy();

    const reopened = await catalog.updateTodoStatus("t1", "todo");
    expect(reopened.status).toBe("todo");
    expect(reopened.docPath).toBe("research/plan.md");
    expect(reopened.completedAt).toBeUndefined();
  });

  it("rejects path traversal, non-markdown reads, and symlinks", async () => {
    const root = await makeTempDir();
    const outside = await makeTempDir();
    await writeFile(join(outside, "secret.md"), "# secret", "utf8");
    await writeFile(join(root, "state.json"), JSON.stringify({ schemaVersion: 1, studioName: "x", focusSummary: "", updatedAt: "", metrics: [], projects: [], accounts: [] }), "utf8");
    await symlink(join(outside, "secret.md"), join(root, "escape.md"));

    const catalog = createStudioOpsCatalog(root);
    await expect(catalog.readDocument("../secret.md")).rejects.toBeInstanceOf(StudioOpsError);
    await expect(catalog.readDocument("state.json")).rejects.toBeInstanceOf(StudioOpsError);
    await expect(catalog.readDocument("escape.md")).rejects.toBeInstanceOf(StudioOpsError);
  });

  it("reads safe image assets and updates account avatars atomically", async () => {
    const root = await makeTempDir();
    await writeFile(
      join(root, "state.json"),
      JSON.stringify({
        schemaVersion: 1,
        studioName: "测试工作台",
        focusSummary: "",
        updatedAt: "2026-11-28T10:00:00Z",
        accounts: [
          {
            id: "doudao-aigc",
            name: "兜导AIGC",
            role: "主号",
            status: "运营中",
            platforms: ["小红书"],
            bio: "第一行简介\n第二行简介",
            handles: [{ platform: "小红书", followers: "225", likes: "4,793", primary: true }],
            platformSnapshots: [
              {
                platform: "小红书",
                accountHandle: "lingjie347",
                followers: 225,
                followerTarget: 500,
                likes: 4793,
                period: "近7日",
                metrics: [{ label: "曝光数", value: "830", delta: "-29%", deltaTone: "down" }],
              },
            ],
            positioning: "一人剧组",
          },
        ],
      }),
      "utf8",
    );

    const catalog = createStudioOpsCatalog(root);
    const pngBytes = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    const uploaded = await catalog.updateAccountAvatar("doudao-aigc", pngBytes, "image/png");
    expect(uploaded.avatarPath).toBe("accounts/avatars/doudao-aigc.png");
    expect(uploaded.account.avatar).toBe("accounts/avatars/doudao-aigc.png");

    const overview = await catalog.getOverview({ includeDocs: false });
    expect(overview.documents).toEqual([]);
    expect(overview.state.accounts[0]).toMatchObject({
      avatar: "accounts/avatars/doudao-aigc.png",
      bio: "第一行简介\n第二行简介",
      handles: [{ platform: "小红书", followers: "225", likes: "4,793", primary: true }],
      platformSnapshots: [
        {
          platform: "小红书",
          accountHandle: "lingjie347",
          followers: 225,
          followerTarget: 500,
          likes: 4793,
          period: "近7日",
          metrics: [{ label: "曝光数", value: "830", delta: "-29%", deltaTone: "down" }],
        },
      ],
    });

    const asset = await catalog.readAsset("accounts/avatars/doudao-aigc.png");
    expect(asset.contentType).toBe("image/png");
    expect(asset.content.equals(pngBytes)).toBe(true);

    await expect(catalog.readAsset("../state.json")).rejects.toBeInstanceOf(StudioOpsError);
    await expect(catalog.readAsset("state.json")).rejects.toBeInstanceOf(StudioOpsError);

    expect(await catalog.readAccountAnalytics("doudao-aigc")).toBeNull();
    await mkdir(join(root, "accounts"), { recursive: true });
    await writeFile(
      join(root, "accounts", "doudao-aigc-analytics.json"),
      JSON.stringify({
        schemaVersion: 1,
        accountId: "doudao-aigc",
        syncedAt: "2026-11-28 13:15",
        history: [
          {
            date: "2026-11-27",
            milestone: "换新简介",
            platforms: { 小红书: { followers: 225, exposure: 136 } },
          },
        ],
        posts: [
          {
            id: "p1",
            title: "纯手工代码",
            publishedAt: "2026-09-19",
            platforms: [{ platform: "抖音", views: 7197, likes: 143, ctr: "30.51%" }],
          },
        ],
        seriesName: "痛点系列",
        seriesEpisodes: [{ code: "EP01", title: "第一期", angle: "废片对比", status: "in_progress" }],
        diagnostics: [{ tone: "info", metric: "CTR 30.5%", insight: "继续做真实痛点" }],
      }),
      "utf8",
    );
    const analytics = await catalog.readAccountAnalytics("doudao-aigc");
    expect(analytics).toMatchObject({
      accountId: "doudao-aigc",
      seriesName: "痛点系列",
      history: [{ date: "2026-11-27", milestone: "换新简介" }],
      posts: [{ id: "p1", title: "纯手工代码" }],
      seriesEpisodes: [{ code: "EP01", status: "in_progress" }],
      diagnostics: [{ tone: "info", metric: "CTR 30.5%" }],
    });
  });

  it("lists and reads studio ops presentation decks while rejecting unsafe deck IDs", async () => {
    const root = await makeTempDir();
    await mkdir(join(root, "decks"), { recursive: true });
    await writeFile(
      join(root, "decks", "ep01-demo.json"),
      JSON.stringify({
        id: "ep01-demo",
        episode: "EP01",
        title: "测试 3D 演播模板",
        aspectRatio: "9:16",
        slides: [
          { id: "s1", type: "cold-open", durationSec: 8, boringTitle: "A", hookTitle: "B" },
          { id: "s2", type: "outro-cta", durationSec: 10, packTitle: "资料包" },
        ],
      }),
      "utf8",
    );

    const catalog = createStudioOpsCatalog(root);
    const listed = await catalog.listDecks();
    expect(listed.available).toBe(true);
    expect(listed.decks).toHaveLength(1);
    expect(listed.decks[0]).toMatchObject({
      id: "ep01-demo",
      episode: "EP01",
      slideCount: 2,
      estimatedSeconds: 18,
    });

    const detail = await catalog.readDeck("ep01-demo");
    expect(detail.slides).toHaveLength(2);
    await expect(catalog.readDeck("../escape")).rejects.toBeInstanceOf(StudioOpsError);
    await expect(catalog.readDeck("missing")).rejects.toBeInstanceOf(StudioOpsError);
  });
});
