import { useState } from 'react';
import { icons } from '../assets/icons';
import { useAuth } from '../context/AuthContext';
import { DEMO_MODE, type UserRole } from '../api/client';
import styles from './Header.module.css';

const ROLE_LABEL: Record<UserRole, string> = {
  admin: 'Administrator',
  operator: 'Operator',
  viewer: 'Viewer (read-only)',
};

function initials(name: string): string {
  const parts = name.replace(/@.*/, '').split(/[\s._-]+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] ?? '?').slice(0, 2);
  return letters.toUpperCase();
}

interface HeaderProps {
  section: string;
  page: string;
  onMenuClick: () => void;
}

export function Header({ section, page, onMenuClick }: HeaderProps) {
  const { logout, user } = useAuth();
  const displayName = user?.fullName || user?.username || 'Signed in';
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <header className={styles.header}>
      <div className={styles.left}>
        <button type="button" aria-label="Toggle navigation" className={styles.menuButton} onClick={onMenuClick}>
          <span />
          <span />
          <span />
        </button>
        <div className={styles.breadcrumb}>
          <span className={styles.section}>{section}</span>
          <icons.chevronBreadcrumb className={styles.chevron} />
          <span className={styles.page}>{page}</span>
        </div>
      </div>

      <div className={styles.operatorWrap}>
        <button
          type="button"
          className={styles.operator}
          onClick={() => setMenuOpen((v) => !v)}
          aria-expanded={menuOpen}
        >
          <div className={styles.avatar}>{initials(displayName)}</div>
          <span className={styles.operatorName}>{displayName}</span>
          <icons.chevronDownDark className={styles.dropdownChevron} />
        </button>

        {menuOpen && (
          <>
            <button
              type="button"
              aria-label="Close menu"
              className={styles.dropdownBackdrop}
              onClick={() => setMenuOpen(false)}
            />
            <div className={styles.dropdownMenu}>
              {user && (
                <div className={styles.dropdownUser}>
                  <div className={styles.dropdownUserId}>{user.username}</div>
                  <div className={styles.dropdownRole}>{DEMO_MODE ? 'Demo mode' : ROLE_LABEL[user.role]}</div>
                </div>
              )}
              {/* Demo mode has no sign-in, so there's nothing to log out of. */}
              {!DEMO_MODE && (
                <button type="button" className={styles.dropdownItem} onClick={logout}>
                  Log Out
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </header>
  );
}
