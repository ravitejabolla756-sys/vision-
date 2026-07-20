import { Suspense } from "react";

import { InvitationAcceptanceForm } from "@/components/invitation-acceptance-form";

export default function AcceptInvitationPage() {
  return (
    <Suspense
      fallback={<p className="text-sm text-steel">Loading invitation...</p>}
    >
      <InvitationAcceptanceForm />
    </Suspense>
  );
}
