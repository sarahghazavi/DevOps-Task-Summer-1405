Name:           nginx-devops
Version:        1.0
Release:        1%{?dist}
Summary:        Nginx config pack for the DevOps task (ports 8090/8008)
License:        MIT
BuildArch:      noarch
Requires:       nginx, httpd-tools, openssl

%description
Configuration, static page and systemd extras for the August 1405 DevOps nginx scenario.

%files
%doc

%changelog
* Tue Sep 01 2026 DevOps Task - 1.0-1
- Initial packaging of nginx scenario configs
