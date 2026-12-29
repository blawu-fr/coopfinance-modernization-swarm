import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { IconLogOut } from "./Icons";

export function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  const isAdmin = user?.id_rol === 1;

  return (
    <header className="navbar">
      <div className="navbar-inner">
        <Link
          id="nav-brand-link"
          to={isAdmin ? "/admin" : "/finanzas"}
          className="brand-link"
        >
          <img
            src="/logo.jpg"
            alt="Logotipo de CoopFinance"
            className="brand-logo"
          />
          <span className="brand-copy">
            <span className="brand-name">CoopFinance</span>
            <span className="brand-tagline">Libro Mayor Cooperativo</span>
          </span>
        </Link>

        {user && (
          <nav className="navbar-nav" aria-label="Navegación principal">
            <NavLink
              id="nav-finanzas-link"
              to="/finanzas"
              className={({ isActive }) =>
                isActive ? "nav-link active" : "nav-link"
              }
            >
              Mis Finanzas
            </NavLink>
            {isAdmin && (
              <NavLink
                id="nav-admin-link"
                to="/admin"
                className={({ isActive }) =>
                  isActive ? "nav-link active" : "nav-link"
                }
              >
                Consola Admin
              </NavLink>
            )}
          </nav>
        )}

        {user && (
          <div className="navbar-user">
            <div className="user-chip">
              <span id="nav-user-name">{user.nombre}</span>
              <span
                id="nav-user-role"
                className={isAdmin ? "badge badge-admin" : "badge badge-member"}
              >
                {isAdmin ? "Admin" : "Socio"}
              </span>
            </div>
            <button
              id="logout-button"
              type="button"
              className="btn btn-secondary btn-compact"
              onClick={handleLogout}
            >
              <IconLogOut />
              <span>Cerrar sesión</span>
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
