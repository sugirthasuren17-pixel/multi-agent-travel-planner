import { BrowserRouter, Route, Routes } from "react-router-dom";
import Landing from "./pages/Landing";
import MapExplorer from "./pages/MapExplorer";
import PlanTrip from "./pages/PlanTrip";
import LiveRun from "./pages/LiveRun";
import TripDashboard from "./pages/TripDashboard";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/plan" element={<PlanTrip />} />
        <Route path="/plan/:jobId" element={<LiveRun />} />
        <Route path="/trips/:planId" element={<TripDashboard />} />
        <Route path="/map" element={<MapExplorer />} />
      </Routes>
    </BrowserRouter>
  );
}
