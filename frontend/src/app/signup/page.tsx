import { redirect } from "next/navigation";

import { SignupForm } from "@/components/signup-form";
import { getServerSession } from "@/lib/server-session";

export default async function SignupPage() {
  const session = await getServerSession();
  if (session) {
    redirect("/dashboard");
  }

  return <SignupForm />;
}
