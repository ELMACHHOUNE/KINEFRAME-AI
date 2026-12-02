import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export function NotFound() {
  return <div className="flex min-h-[60vh] items-center justify-center"><div className="text-center"><p className="overline mb-3">404</p><h1 className="display-title text-3xl">Page not found</h1><Button asChild className="mt-5" variant="secondary"><Link to="/app/dashboard">Back to workspace</Link></Button></div></div>;
}
