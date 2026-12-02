import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Film } from "lucide-react";
import { toast } from "sonner";
import { useAuthStore } from "@/lib/store";
import { errorMessage } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";

export function Login() {
  const [busy, setBusy] = useState(false);
  const login = useAuthStore((state) => state.login);
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || "/app/dashboard";

  async function onSubmit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await login(form.get("email").toString().trim(), form.get("password").toString());
      navigate(from, { replace: true });
    } catch (error) {
      toast.error(errorMessage(error, "Could not sign in"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen bg-background lg:grid-cols-2">
      <div className="hidden border-r border-line bg-secondary p-12 lg:flex lg:flex-col lg:justify-between">
        <Link to="/" className="flex items-center gap-2 font-display font-semibold"><Film size={16} className="text-accentHover" /> KINEFRAME AI</Link>
        <div><p className="overline mb-3">Cinematic workspace</p><h1 className="display-title max-w-md text-4xl">Turn your next sketch into a shot.</h1><p className="mt-4 max-w-md text-sm leading-6 text-muted">Real panel detection, editable camera movement, deterministic FFmpeg rendering, and downloadable exports.</p></div>
        <p className="text-xs text-muted">Secure session ? Private media ? CPU-compatible baseline</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <Link to="/" className="mb-8 inline-flex items-center gap-2 font-display font-semibold lg:hidden"><Film size={15} /> KINEFRAME AI</Link>
          <h1 className="display-title text-3xl">Welcome back</h1><p className="mt-2 text-sm text-muted">Sign in to your cinematic workspace.</p>
          <form className="mt-8 space-y-4" onSubmit={onSubmit}>
            <div><Label htmlFor="email">Email</Label><Input id="email" name="email" type="email" autoComplete="email" required /></div>
            <div><Label htmlFor="password">Password</Label><Input id="password" name="password" type="password" autoComplete="current-password" required /></div>
            <Button type="submit" className="w-full" disabled={busy}>{busy ? "Signing in..." : "Sign in"}</Button>
          </form>
          <p className="mt-6 text-center text-sm text-muted">No account? <Link to="/register" className="text-accentHover hover:underline">Create one</Link></p>
        </div>
      </div>
    </div>
  );
}
