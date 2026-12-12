import type { ComponentProps } from 'react';
import { useTranslation } from 'react-i18next';
import type { components } from '../api/generated/schema';

type UserSummary = components['schemas']['UserSummary'];

type PersonPickerProps = Omit<ComponentProps<'select'>, 'children'> & {
  /** Kun brugere, der er gyldige i den relevante tenant/enhed (05 §6.3). */
  people: UserSummary[];
};

/** Personvælger over gyldige brugere; tastaturbetjent native select (05 §11.2, §12). */
export function PersonPicker({ people, className, ...props }: PersonPickerProps) {
  const { t } = useTranslation();
  return (
    <select className={className ?? 'select'} {...props}>
      <option value="">{t('form.choosePerson')}</option>
      {people.map((person) => (
        <option key={person.id} value={person.id}>
          {person.email ? `${person.displayName} (${person.email})` : person.displayName}
        </option>
      ))}
    </select>
  );
}
