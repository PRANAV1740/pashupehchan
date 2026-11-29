/**
 * API contract check (compile-time).
 *
 * `generated/api-schema.ts` is generated from the backend's OpenAPI schema
 * (`npm run api:types`). These checks make `tsc` fail if:
 *   - a response field the app READS is missing from the server's response model
 *     (renamed/removed on the server), or
 *   - a request field the app SENDS is not accepted by the server's request model
 *     (several request models reject unknown fields).
 * CI regenerates the schema and fails if the committed file is stale.
 */
import type { components } from "./generated/api-schema";
import type {
  Animal,
  AppEvent,
  Consent,
  DemoAccount,
  DemoOtp,
  EnrolResult,
  HealthCase,
  HouseholdAccess,
  IdentifyResult,
  Me,
  Reminder,
  SessionInfo,
} from "./types";

type S = components["schemas"];

/** never unless every key the client uses exists on the server type. */
type Missing<Server, Client> = Exclude<keyof Client, keyof Server>;
type Ok<T extends never> = T;

// ----------------------------------------------------------- responses the app reads
export type ResponseContract = [
  Ok<Missing<S["AnimalOut"], Animal>>,
  Ok<Missing<S["HouseholdAccessOut"], HouseholdAccess>>,
  Ok<Missing<S["MeOut"], Me>>,
  Ok<Missing<S["SessionOut"], SessionInfo>>,
  Ok<Missing<S["DemoAccountOut"], DemoAccount>>,
  Ok<Missing<S["DemoOtpOut"], DemoOtp>>,
  Ok<Missing<S["ConsentOut"], Consent>>,
  Ok<Missing<S["EventOut"], AppEvent>>,
  Ok<Missing<S["ReminderOut"], Reminder>>,
  Ok<Missing<S["IdentifyResult"], IdentifyResult>>,
  Ok<Missing<S["EnrolResult"], EnrolResult>>,
  Ok<Missing<S["CaseOut"], HealthCase>>,
];

// ------------------------------------------------------------ requests the app sends
type EventInput = Parameters<typeof import("./api").api.createEvent>[0];
type CaseInput = Parameters<typeof import("./api").api.createCase>[0];

export type RequestContract = [
  Ok<Missing<S["EventCreate"], EventInput>>,
  Ok<Missing<S["CaseCreate"], CaseInput>>,
];
