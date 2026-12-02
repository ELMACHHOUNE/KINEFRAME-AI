import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Film } from "lucide-react";
import { toast } from "sonner";
import { useAuthStore } from "@/lib/store";
import { errorMessage } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";

export function Register() {
  const [busy, setBusy] = useState(false);
  const register = useAuthStore((state) => state.register);
  const navigate = useNavigate();

  async function onSubmit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await register(form.get("name").toString().trim(), form.get("email").toString().trim(), form.get("password").toString());
      navigate("/app/dashboard", { replace: true });
    } catch (error) {
      toast.error(errorMessage(error, "Could not create account"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="w-full max-w-sm">
        <Link to="/" className="mb-8 inline-flex items-center gap-2 font-display font-semibold"><Film size={15} className="text-accentHover" /> KINEFRAME AI</Link>
        <h1 className="display-title text-3xl">Create your first animatic</h1><p className="mt-2 text-sm text-muted">Start free with the CPU-compatible cinematic baseline.</p>
        <form className="mt-8 space-y-4" onSubmit={onSubmit}>
          <div><Label htmlFor="name">Name</Label><Input id="name" name="name" autoComplete="name" required minLength={2} /></div>
          <div><Label htmlFor="email">Email</Label><Input id="email" name="email" type="email" autoComplete="email" required /></div>
          <div><Label htmlFor="password">Password</Label><Input id="password" name="password" type="password" autoComplete="new-password" required minLength={8} pattern="(?=.*[A-Za-z])(?=.*\d).{8,}" /><p className="mt-1 text-[11px] text-muted">At least 8 characters with letters and numbers.</p></div>
          <Button type="submit" className="w-full" disabled={busy}>{busy ? "Creating account..." : "Create account"}</Button>
        </form>
        <p className="mt-6 text-center text-sm text-muted">Already have an account? <Link to="/login" className="text-accentHover hover:underline">Sign in</Link></p>
      </div>
    </div>
  );
}
