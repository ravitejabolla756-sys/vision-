import { LoginForm } from "@/components/login-form";
import { getServerSession } from "@/lib/server-session";
import { redirect } from "next/navigation";

export default async function LoginPage() {
  const session = await getServerSession();
  if (session) {
    redirect("/dashboard");
  }

  return <LoginForm />;
}
