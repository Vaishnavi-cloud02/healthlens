export default function Privacy() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-12">
      <h1 className="text-[2rem] font-medium tracking-[-0.03em]">HealthLens privacy</h1>
      <p className="mt-6 text-[15px] leading-7">
        HealthLens reads the Health Connect categories you allow: steps, heart rate, sleep, and calories burned. It does not read exercise sessions, because the Android plugin does not provide them.
      </p>
      <p className="mt-4 text-[15px] leading-7">
        Readings are stored on your HealthLens account with the source marked as Health Connect. Typed readings stay separate. HealthLens does not sell this data and does not use one heart-rate number to diagnose a condition.
      </p>
      <p className="mt-4 text-[15px] leading-7">
        You can turn access off in the Health Connect app. That stops new reads. Readings already saved stay until you delete them in HealthLens.
      </p>
    </main>
  );
}
