"use client";
export const cities = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
];
const diets = [
  ["nonveg", "Everything"],
  ["veg", "Vegetarian"],
  ["jain", "Jain"],
  ["eggetarian", "Eggetarian"],
];
const exclusions = [
  ["peanut", "Peanut"],
  ["tree_nut", "Tree nut"],
  ["dairy", "Dairy"],
  ["gluten", "Gluten"],
  ["egg", "Egg"],
  ["soy", "Soy"],
  ["shellfish", "Shellfish"],
  ["fish", "Fish"],
];

function Toggle({
  on,
  set,
  name,
}: {
  on: boolean;
  set: () => void;
  name: string;
}) {
  return (
    <button
      type="button"
      className={"tog" + (on ? " on" : "")}
      aria-pressed={on}
      onClick={set}
    >
      {name}
    </button>
  );
}

export function DietChoice({
  value,
  set,
}: {
  value: string;
  set: (diet: string) => void;
}) {
  return (
    <div className="row wrap g8">
      {diets.map(([id, name]) => (
        <Toggle key={id} name={name} on={value === id} set={() => set(id)} />
      ))}
    </div>
  );
}

/** With `none`, having no allergies is an answer to give rather than a default. */
export function AllergenChoice({
  value,
  set,
  none,
  setNone,
}: {
  value: string[];
  set: (allergens: string[]) => void;
  none?: boolean;
  setNone?: (none: boolean) => void;
}) {
  return (
    <div className="row wrap g8">
      {exclusions.map(([id, name]) => {
        const on = value.includes(id);
        return (
          <Toggle
            key={id}
            name={name}
            on={on}
            set={() => {
              setNone?.(false);
              set(on ? value.filter((a) => a !== id) : [...value, id]);
            }}
          />
        );
      })}
      {setNone && (
        <Toggle
          name="None of these"
          on={!!none}
          set={() => {
            setNone(!none);
            set([]);
          }}
        />
      )}
    </div>
  );
}
