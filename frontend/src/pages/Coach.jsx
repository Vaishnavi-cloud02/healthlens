import PageHeader from "../components/PageHeader";
import Assistant from "./Assistant";
import Recommendations from "./Recommendations";

export default function Coach() {
  return (
    <div>
      <PageHeader
        title="AI Health Coach"
        lede="One place for suggestions from your saved records and for questions about them. Food ideas are not a treatment, and this is not a diagnosis."
      />
      <Recommendations embedded />
      <div className="mt-12 border-t border-line pt-8">
        <h2 className="text-[15px] font-medium">Ask a follow-up</h2>
        <p className="mt-2 max-w-xl text-[14px] leading-6 text-quiet">
          Questions use your confirmed results and what you logged. A missing record is left out.
        </p>
        <div className="mt-4">
          <Assistant embedded />
        </div>
      </div>
    </div>
  );
}
