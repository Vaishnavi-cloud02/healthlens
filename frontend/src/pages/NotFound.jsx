import { useDocumentTitle } from "../hooks/useDocumentTitle";
import PageHeader from "../components/PageHeader";
import TextLink from "../components/TextLink";

export default function NotFound() {
  useDocumentTitle("Not found · HealthLens");

  return (
    <div>
      <PageHeader
        title="This page is not part of HealthLens"
        lede="The address does not match a section of the app."
      />
      <p className="mt-8">
        <TextLink to="/">Back to today</TextLink>
      </p>
    </div>
  );
}
