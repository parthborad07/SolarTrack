from django import forms
from django.contrib.auth.models import User
from .models import EnergyReading, SolarProfile, RentEntry


class EnergyReadingForm(forms.ModelForm):
    class Meta:
        model = EnergyReading
        fields = [
            "reading_date",
            "generation_kwh",
            "solar_power_kw",
            "grid_import_kwh",
            "grid_export_kwh",
            "torrent_ip_md_kw",
        ]
        labels = {
            "reading_date": "Reading date",
            "generation_kwh": "Solar meter — cumulative energy (kWh)",
            "solar_power_kw": "Solar meter — power / IMD display (kW)",
            "grid_import_kwh": "Torrent — IP kWh",
            "grid_export_kwh": "Torrent — EP kWh register 1",
            "torrent_ip_md_kw": "Torrent — IP MD (kW)",
        }
        widgets = {
            "reading_date": forms.DateInput(
                format="%Y-%m-%d",
                attrs={
                    "type": "date",
                    "class": "form-control",
                },
            ),
            "generation_kwh": forms.NumberInput(attrs={
                "step": "0.01",
                "min": "0",
                "class": "form-control",
            }),
            "solar_power_kw": forms.NumberInput(attrs={
                "step": "0.001",
                "min": "0",
                "class": "form-control",
            }),
            "grid_import_kwh": forms.NumberInput(attrs={
                "step": "0.01",
                "min": "0",
                "class": "form-control",
            }),
            "grid_export_kwh": forms.NumberInput(attrs={
                "step": "0.01",
                "min": "0",
                "class": "form-control",
            }),
            "torrent_ip_md_kw": forms.NumberInput(attrs={
                "step": "0.001",
                "min": "0",
                "class": "form-control",
            }),
        }

class SolarProfileForm(forms.ModelForm):
    class Meta:
        model = SolarProfile
        fields = [
            "system_name",
            "capacity_kw",
            "installation_date",
            "city",
            "consumer_no",
            "solar_buyback_rate",
        ]
        labels = {
            "system_name": "Solar System Name",
            "capacity_kw": "System Capacity (kW)",
            "installation_date": "Installation Date",
            "city": "City",
            "consumer_no": "Torrent Consumer / Service No",
            "solar_buyback_rate": "Surplus Solar Buyback Rate (Rs/unit)",
        }
        widgets = {
            "system_name": forms.TextInput(attrs={
                "class": "form-control",
            }),
            "capacity_kw": forms.NumberInput(attrs={
                "step": "0.01",
                "min": "0",
                "class": "form-control",
            }),
            "installation_date": forms.DateInput(attrs={
                "type": "date",
                "class": "form-control",
            }),
            "city": forms.TextInput(attrs={
                "class": "form-control",
            }),
            "consumer_no": forms.TextInput(attrs={
                "class": "form-control",
            }),
            "solar_buyback_rate": forms.NumberInput(attrs={
                "step": "0.01",
                "min": "0",
                "class": "form-control",
            }),
        }


class SignUpForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        required=True,
        label="Username",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter username (e.g. solarpark)",
            "autocomplete": "username",
        })
    )
    full_name = forms.CharField(
        max_length=100,
        required=False,
        label="Full Name",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Your full name",
        })
    )
    email = forms.EmailField(
        required=False,
        label="Email Address",
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "name@example.com",
            "autocomplete": "email",
        })
    )
    password = forms.CharField(
        required=True,
        label="Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Create password (min 4 characters)",
            "autocomplete": "new-password",
        })
    )
    confirm_password = forms.CharField(
        required=True,
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Confirm your password",
            "autocomplete": "new-password",
        })
    )

    # Solar plant setup details
    system_name = forms.CharField(
        max_length=100,
        required=False,
        initial="Home Rooftop Solar",
        label="Solar Plant Name",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Home Rooftop Solar",
        })
    )
    capacity_kw = forms.DecimalField(
        max_digits=8,
        decimal_places=2,
        required=False,
        initial=3.69,
        label="Plant Capacity (kW)",
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "0.01",
            "min": "0.1",
            "placeholder": "e.g. 3.69",
        })
    )
    city = forms.CharField(
        max_length=100,
        required=False,
        initial="Ahmedabad",
        label="City",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Ahmedabad, Surat, Gandhinagar",
        })
    )
    consumer_no = forms.CharField(
        max_length=50,
        required=False,
        label="Torrent Consumer / Service No (Optional)",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 100234567",
        })
    )
    installation_date = forms.DateField(
        required=False,
        label="Installation Date",
        widget=forms.DateInput(attrs={
            "type": "date",
            "class": "form-control",
        })
    )

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken. Please choose another one.")
        return username

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")

        if password and confirm_password and password != confirm_password:
            self.add_error("confirm_password", "Passwords do not match.")

        if password and len(password) < 4:
            self.add_error("password", "Password must be at least 4 characters.")

        return cleaned_data

    def save(self):
        username = self.cleaned_data["username"]
        password = self.cleaned_data["password"]
        email = self.cleaned_data.get("email", "")
        full_name = self.cleaned_data.get("full_name", "")

        user = User.objects.create_user(
            username=username,
            password=password,
            email=email,
            first_name=full_name,
        )

        system_name = self.cleaned_data.get("system_name") or "Home Rooftop Solar"
        capacity_kw = self.cleaned_data.get("capacity_kw") or 3.69
        installation_date = self.cleaned_data.get("installation_date")
        city = self.cleaned_data.get("city") or "Ahmedabad"
        consumer_no = self.cleaned_data.get("consumer_no") or ""

        SolarProfile.objects.create(
            user=user,
            system_name=system_name,
            capacity_kw=capacity_kw,
            installation_date=installation_date,
            city=city,
            consumer_no=consumer_no,
        )

        return user


class RentEntryForm(forms.ModelForm):
    class Meta:
        model = RentEntry
        fields = [
            "rent_month",
            "rent_year",
            "receive_date",
            "rent_amount",
            "unit_from_to",
            "units",
            "unit_price",
            "total_amount",
            "paid_from",
            "paid_to",
            "payment_mode",
            "notes",
        ]
        labels = {
            "rent_month": "Rent Month",
            "rent_year": "Year",
            "receive_date": "Receive Date",
            "rent_amount": "Rent Amount (Rs)",
            "unit_from_to": "Unit Range (From - To)",
            "units": "Units Used",
            "unit_price": "Unit Price (Rs)",
            "total_amount": "Total Amount (Rs)",
            "paid_from": "From (Tenant)",
            "paid_to": "To (Receiver)",
            "payment_mode": "Payment Mode",
            "notes": "Notes / Settlement Details",
        }
        widgets = {
            "rent_month": forms.Select(attrs={"class": "form-select"}),
            "rent_year": forms.NumberInput(attrs={"class": "form-control", "min": "2020", "max": "2100"}),
            "receive_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}),
            "rent_amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0", "placeholder": "e.g. 6100"}),
            "unit_from_to": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. 300-500"}),
            "units": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0", "placeholder": "e.g. 200"}),
            "unit_price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0", "placeholder": "e.g. 8"}),
            "total_amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0", "placeholder": "Auto or custom total"}),
            "paid_from": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. divyesh bhai"}),
            "paid_to": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. parth"}),
            "payment_mode": forms.Select(attrs={"class": "form-select"}),
            "notes": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. 4800 ghee + 1300 shing = 6100"}),
        }