import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { useI18n } from "../i18n";
import type { HouseholdAccess } from "../types";
import CaseScreen from "./CaseScreen";

interface Props {
  caseId: string;
  onToast: (msg: string) => void;
}

/** A shared case opened from the organisation's queue: resolves the caller's
 *  (staff) access to that household, then shows the normal case screen. */
export default function OrgCaseScreen({ caseId, onToast }: Props) {
  const { t } = useI18n();
  const [hh, setHh] = useState<HouseholdAccess | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const c = await api.getCase(caseId);
        setHh(await api.getHousehold(c.household_id));
      } catch (e) {
        setError(e instanceof ApiError && e.status === 403 ? t("access.denied") : String(e));
      }
    })();
  }, [caseId, t]);

  if (error) return <div className="card center">{error}</div>;
  if (!hh) return <div className="spinner" />;
  return <CaseScreen caseId={caseId} household={hh} onToast={onToast} />;
}
