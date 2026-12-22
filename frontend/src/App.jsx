import { BrowserRouter, Route, Routes } from "react-router-dom";
import Landing from "./pages/Landing";
import MapExplorer from "./pages/MapExplorer";
import PlanTrip from "./pages/PlanTrip";
import LiveRun from "./pages/LiveRun";
import TripDashboard from "./pages/TripDashboard";
import MyTrips from "./pages/MyTrips";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/plan" element={<PlanTrip />} />
        <Route path="/plan/:jobId" element={<LiveRun />} />
        <Route path="/trips" element={<MyTrips />} />
        <Route path="/trips/:planId" element={<TripDashboard />} />
        <Route path="/map" element={<MapExplorer />} />
      </Routes>
    </BrowserRouter>
  );
}
