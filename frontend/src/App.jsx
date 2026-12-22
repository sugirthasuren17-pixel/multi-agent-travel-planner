import { BrowserRouter, Route, Routes } from "react-router-dom";
import Landing from "./pages/Landing";
import LoginPage from "./pages/LoginPage";
import MapExplorer from "./pages/MapExplorer";
import PlanTrip from "./pages/PlanTrip";
import LiveRun from "./pages/LiveRun";
import MyTrips from "./pages/MyTrips";
import TripDashboard from "./pages/TripDashboard";
import RequireAuth from "./components/RequireAuth";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/map" element={<MapExplorer />} />
        <Route path="/plan" element={<RequireAuth><PlanTrip /></RequireAuth>} />
        <Route path="/plan/:jobId" element={<RequireAuth><LiveRun /></RequireAuth>} />
        <Route path="/trips" element={<RequireAuth><MyTrips /></RequireAuth>} />
        <Route path="/trips/:planId" element={<RequireAuth><TripDashboard /></RequireAuth>} />
      </Routes>
    </BrowserRouter>
  );
}
