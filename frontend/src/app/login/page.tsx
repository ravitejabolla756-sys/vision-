import { LoginForm } from "@/components/login-form";
import { getServerSession } from "@/lib/server-session";
import { redirect } from "next/navigation";
import { Suspense } from "react";

export default async function LoginPage() {
  const session = await getServerSession();
  if (session) {
    redirect("/dashboard");
  }

  return (
    <Suspense fallback={<p className="text-sm text-steel">Loading login...</p>}>
      <LoginForm />
    </Suspense>
  );
}
