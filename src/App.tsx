import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useParams } from "react-router-dom";
import { projectStoryOverviewPath } from "./lib/routes";
import { ProjectLibraryPage } from "./pages/ProjectLibraryPage";
import { ProjectStoryPage } from "./pages/ProjectStoryPage";
import { NotFoundPage, ProjectsPage } from "./pages/ProjectsPage";
import { PracticeReferencePlayerProvider } from "./components/practice/PracticeReferencePlayer";

const DirectorKnowledgePage = lazy(() => import("./pages/DirectorKnowledgePage").then((module) => ({ default: module.DirectorKnowledgePage })));
const WeeklyRadarListPage = lazy(() => import("./pages/WeeklyRadarPage").then((module) => ({ default: module.WeeklyRadarListPage })));
const WeeklyRadarDetailPage = lazy(() => import("./pages/WeeklyRadarPage").then((module) => ({ default: module.WeeklyRadarDetailPage })));

const VideoPracticeListPage = lazy(() => import("./pages/VideoPracticePage").then((module) => ({ default: module.VideoPracticeListPage })));
const VideoPracticeDetailPage = lazy(() => import("./pages/VideoPracticePage").then((module) => ({ default: module.VideoPracticeDetailPage })));
const StudioOpsPage = lazy(() => import("./pages/StudioOpsPage").then((module) => ({ default: module.StudioOpsPage })));
const StudioOpsDeckPage = lazy(() => import("./pages/StudioOpsDeckPage").then((module) => ({ default: module.StudioOpsDeckPage })));
const StudioOpsStingerStudio = lazy(() => import("./pages/StudioOpsStingerStudio").then((module) => ({ default: module.StudioOpsStingerStudio })));
const Ep02ThreeStage = lazy(() => import("./pages/Ep02ThreeStage").then((module) => ({ default: module.Ep02ThreeStage })));
const Ep02MotionPage = lazy(() => import("./pages/Ep02MotionPage").then((module) => ({ default: module.Ep02MotionPage })));
const Ep04MotionPage = lazy(() => import("./pages/Ep04MotionPage").then((module) => ({ default: module.Ep04MotionPage })));
const Stage3DPage = lazy(() => import("./pages/Stage3DPage"));

function ProjectRedirect() {
  const { projectId = "" } = useParams();
  return <Navigate to={projectStoryOverviewPath(projectId)} replace />;
}

export default function App() {
  return (
    <PracticeReferencePlayerProvider><Routes>
      <Route path="/" element={<ProjectsPage />} />
      <Route path="/stage3d" element={<Suspense fallback={<div className="route-error-page"><p>正在打开 3D 机位白模台…</p></div>}><Stage3DPage /></Suspense>} />
      <Route path="/studio-ops" element={<Suspense fallback={<div className="route-error-page"><p>正在打开运营管家…</p></div>}><StudioOpsPage /></Suspense>}>
        <Route index element={null} />
        <Route path="accounts/:accountId" element={null} />
      </Route>
      <Route path="/studio-ops/deck" element={<Suspense fallback={<div className="route-error-page"><p>正在启动 3D 分享演播台…</p></div>}><StudioOpsDeckPage /></Suspense>} />
      <Route path="/studio-ops/deck/:deckId" element={<Suspense fallback={<div className="route-error-page"><p>正在启动 3D 分享演播台…</p></div>}><StudioOpsDeckPage /></Suspense>} />
      <Route path="/studio-ops/stingers" element={<Suspense fallback={<div className="route-error-page"><p>正在启动 3D 转场渲染台…</p></div>}><StudioOpsStingerStudio /></Suspense>} />
      <Route path="/studio-ops/ep02-stage" element={<Suspense fallback={<div className="route-error-page"><p>正在启动 EP02 3D 片场…</p></div>}><Ep02ThreeStage /></Suspense>} />
      <Route path="/studio-ops/ep02-motion" element={<Suspense fallback={<div className="route-error-page"><p>正在启动 EP02 2D 动效片场…</p></div>}><Ep02MotionPage /></Suspense>} />
      <Route path="/studio-ops/ep04-lab" element={<Suspense fallback={<div className="route-error-page"><p>正在启动 EP04 硬核参数动效片场…</p></div>}><Ep04MotionPage /></Suspense>} />
      <Route path="/knowledge/*" element={<Suspense fallback={<div className="route-error-page"><p>正在打开导演知识库…</p></div>}><DirectorKnowledgePage /></Suspense>} />
      <Route path="/ai-video-practice" element={<Suspense fallback={<div className="route-error-page"><p>正在打开 AI 视频练习室…</p></div>}><VideoPracticeListPage /></Suspense>} />
      <Route path="/ai-video-practice/:exerciseId" element={<Suspense fallback={<div className="route-error-page"><p>正在打开练习详情…</p></div>}><VideoPracticeDetailPage /></Suspense>} />
      <Route path="/ai-video-radar" element={<Suspense fallback={<div className="route-error-page"><p>正在打开 AI 视频一周雷达…</p></div>}><WeeklyRadarListPage /></Suspense>} />
      <Route path="/ai-video-radar/reports/:reportId" element={<Suspense fallback={<div className="route-error-page"><p>正在打开 AI 视频一周雷达…</p></div>}><WeeklyRadarDetailPage /></Suspense>} />
      <Route path="/projects/:projectId" element={<ProjectRedirect />} />
      <Route path="/projects/:projectId/story" element={<ProjectStoryPage />} />
      <Route path="/projects/:projectId/story/characters/:characterId" element={<ProjectStoryPage />} />
      <Route path="/projects/:projectId/story/locations/:locationId" element={<ProjectStoryPage />} />
      <Route path="/projects/:projectId/story/episodes/:episodeId" element={<ProjectStoryPage />} />
      <Route path="/projects/:projectId/story/episodes/:episodeId/scenes/:sceneId" element={<ProjectStoryPage />} />
      <Route path="/projects/:projectId/library/*" element={<ProjectLibraryPage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes></PracticeReferencePlayerProvider>
  );
}
