"use client";
import { type ReactNode, useEffect, useState } from "react";
import { api } from "../lib/api";
import { useTwiggy, type Screen } from "../order/store";
import { Note } from "../ui/parts";
import { Split, BagPanel } from "./Split";
import { SignIn } from "./SignIn";
import { AddressForm } from "./AddressForm";
import { AllergenChoice, DietChoice } from "./choices";

/** What a person finishes once before ordering. The server decides what is left. */
export function Setup() {
  const { state, route, go } = useTwiggy();
  const { needs } = state;
  // The part of the URL after the screen says where to return to.
  const editing = route.id === "address" && !!state.email;
  const next: Screen =
    route.id === "genie" || route.id === "group" ? route.id : "checkout";
  useEffect(() => {
    if (!needs && !editing) go(next);
  }, [needs, editing, next, go]);
  const step = editing ? "ADDRESS_REQUIRED" : needs;
  const steps = ["SIGN_IN_REQUIRED", "ADDRESS_REQUIRED", "PREFERENCES_REQUIRED"];
  const progress = !editing && step && (
    <div className="col g8">
      <p className="soft">
        Step {steps.indexOf(step) + 1} of 3 before your first order
      </p>
      <ol className="setupSteps" aria-hidden="true">
        {steps.map((s, i) => (
          <li key={s} className={i <= steps.indexOf(step) ? "on" : ""} />
        ))}
      </ol>
    </div>
  );
  return (
    <main style={{ width: "100%" }}>
      {step === "SIGN_IN_REQUIRED" && <SignIn inSetup>{progress}</SignIn>}
      {step === "ADDRESS_REQUIRED" && (
        <AddressForm saved={() => editing && go("prefs")}>
          {progress}
          <div className="col g8">
            <h1 className="d1">
              {editing && state.address
                ? "Change your address"
                : "Where should we deliver?"}
            </h1>
            <p className="lead">
              Delivery times and the map use this. It’s a simulation, so nothing
              is sent there.
            </p>
          </div>
        </AddressForm>
      )}
      {step === "PREFERENCES_REQUIRED" && <Food>{progress}</Food>}
    </main>
  );
}

function Food({ children }: { children: ReactNode }) {
  const { state, run, load } = useTwiggy();
  const { profile } = state;
  // The guest defaults are not an answer, so they aren’t shown as chosen.
  const [diet, setDiet] = useState(
    profile.diet === "nonveg" ? "" : profile.diet,
  );
  const [allergens, setAllergens] = useState(profile.allergens);
  const [none, setNone] = useState(false);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    await run(async () => {
      await api("profile", { diet, allergens, confirmed: true }, "PATCH");
      await load();
    });
    setBusy(false);
  };
  return (
    <Split panel={<BagPanel empty="curries" />}>
      {children}
      <div className="col g8">
        <h1 className="d1">What should we keep out?</h1>
        <p className="lead">
          We’ll hide dishes that don’t fit. You can change this later.
        </p>
      </div>
      <section className="col g8">
        <h2 className="t1">How do you eat?</h2>
        <DietChoice value={diet} set={setDiet} />
      </section>
      <section className="col g8">
        <h2 className="t1">Do you have any allergies?</h2>
        <AllergenChoice
          value={allergens}
          set={setAllergens}
          none={none}
          setNone={setNone}
        />
      </section>
      <Note tone="warn">
        We can only filter what kitchens list. A dish with no allergens listed
        may still contain one, so ask the kitchen if it matters.
      </Note>
      <button
        className="btn big"
        disabled={busy || !diet || !(none || allergens.length)}
        onClick={save}
      >
        Save and continue
      </button>
    </Split>
  );
}
