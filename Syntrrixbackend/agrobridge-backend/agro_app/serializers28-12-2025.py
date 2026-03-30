from django.contrib.auth.hashers import check_password, make_password
from rest_framework import serializers

from .models import User, UserMeta, UserRole, Supplier, Product, ProductPurchase, ProductPurchaseItem, SupplierPayment, InventoryTransaction

# InventoryTransaction serializer for stock in/out
class InventoryTransactionSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    batch_name = serializers.CharField(read_only=True)

    class Meta:
        model = InventoryTransaction
        fields = [
            "transaction_id",
            "product",
            "product_name",
            "batch_name",
            "quantity",
            "transaction_type",
            "reason",
            "reference_id",
            "date",
            "created_at",
        ]
        extra_kwargs = {
            "transaction_id": {"read_only": True},
            "created_at": {"read_only": True},
            "product_name": {"read_only": True},
            "batch_name": {"read_only": True},
        }

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than 0.")
        return value

    def validate(self, attrs):
        # Ensure transaction_type is valid
        if attrs.get('transaction_type') not in [InventoryTransaction.TRANSACTION_TYPE_IN, InventoryTransaction.TRANSACTION_TYPE_OUT]:
            raise serializers.ValidationError("Invalid transaction type.")
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    default_error_messages = {
        "invalid_credentials": "Invalid email or password.",
        "inactive": "User account is inactive.",
    }

    def validate(self, attrs):
        email = attrs.get("email")
        password = attrs.get("password")

        try:
            user = User.objects.select_related("role", "meta").get(email=email)
        except User.DoesNotExist as exc:
            raise serializers.ValidationError(
                self.error_messages["invalid_credentials"],
                code="invalid_credentials",
            ) from exc

        if not check_password(password, user.password):
            raise serializers.ValidationError(
                self.error_messages["invalid_credentials"],
                code="invalid_credentials",
            )

        if user.status != User.STATUS_ACTIVE:
            raise serializers.ValidationError(
                self.error_messages["inactive"],
                code="inactive",
            )

        attrs["user"] = user
        return attrs


class BaseRegistrationSerializer(serializers.ModelSerializer):
    role_id = None

    class Meta:
        model = User
        fields = [
            "full_name",
            "password",
            "email",
            "phone",
            "company_name",
            "gst_number",
            "address",
            "status",
        ]
        extra_kwargs = {
            "password": {"write_only": True},
            "status": {"required": False},
            "company_name": {"required": False, "allow_blank": True},
            "gst_number": {"required": False, "allow_blank": True},
            "address": {"required": False, "allow_blank": True},
        }

    def create(self, validated_data):
        validated_data["password"] = make_password(validated_data["password"])
        if not self.role_id:
            raise serializers.ValidationError("Role is not configured.")
        try:
            role = UserRole.objects.get(role_id=self.role_id)
        except UserRole.DoesNotExist as exc:
            raise serializers.ValidationError("Role not found.") from exc
        status_value = validated_data.get("status") or User.STATUS_PENDING
        validated_data["status"] = status_value
        return User.objects.create(role=role, **validated_data)


class BuyerRegistrationSerializer(BaseRegistrationSerializer):
    role_id = UserRole.ROLE_BUYER


class SellerRegistrationSerializer(BaseRegistrationSerializer):
    role_id = UserRole.ROLE_SELLER

    pan_number = serializers.CharField(max_length=10)
    account_holder_name = serializers.CharField(max_length=150)
    account_number = serializers.CharField(max_length=30)
    ifsc_code = serializers.CharField(max_length=11)
    bank_name = serializers.CharField(max_length=120)

    class Meta(BaseRegistrationSerializer.Meta):
        fields = BaseRegistrationSerializer.Meta.fields + [
            "pan_number",
            "account_holder_name",
            "account_number",
            "ifsc_code",
            "bank_name",
        ]

    def create(self, validated_data):
        meta_fields = {
            "pan_number": validated_data.pop("pan_number"),
            "account_holder_name": validated_data.pop("account_holder_name"),
            "account_number": validated_data.pop("account_number"),
            "ifsc_code": validated_data.pop("ifsc_code"),
            "bank_name": validated_data.pop("bank_name"),
        }
        user = super().create(validated_data)
        UserMeta.objects.create(user=user, **meta_fields)
        return user


class UserDetailSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    meta = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "company_name",
            "gst_number",
            "address",
            "status",
            "role",
            "meta",
            "created_at",
            "updated_at",
        ]

    def get_role(self, obj):
        return {
            "id": obj.role.role_id,
            "name": obj.role.name,
        }

    def get_meta(self, obj):
        if not hasattr(obj, "meta") or obj.meta is None:
            return None
        return {
            "pan_number": obj.meta.pan_number,
            "account_holder_name": obj.meta.account_holder_name,
            "account_number": obj.meta.account_number,
            "ifsc_code": obj.meta.ifsc_code,
            "bank_name": obj.meta.bank_name,
        }


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = [
            "supplier_id",
            "supplier_name",
            "email_id",
            "seller_user",
            "mobile_number",
            "whatsapp_number",
            "business_name",
            "address",
            "gst_number",
            "payment_type",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "supplier_id": {"read_only": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
            "whatsapp_number": {"required": False, "allow_blank": True},
            "business_name": {"required": False, "allow_blank": True},
            "address": {"required": False, "allow_blank": True},
            "gst_number": {"required": False, "allow_blank": True},
        }

    def validate_seller_user(self, value):
        """Validate that the seller_user is actually a seller."""
        if value.role.role_id != UserRole.ROLE_SELLER:
            raise serializers.ValidationError(
                "The provided user must have a seller role."
            )
        return value


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = [
            "product_id",
            "product_name",
            "category",
            "brand",
            "unit",
            "purchase_price",
            "sale_price",
            "mrp",
            "gst",
            "minimum_stock_alert",
            "barcode",
            "description",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "product_id": {"read_only": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
            "barcode": {"required": False},
        }

    def create(self, validated_data):
        # Auto-generate barcode if not provided
        if not validated_data.get("barcode"):
            import uuid
            validated_data["barcode"] = str(uuid.uuid4())
        return super().create(validated_data)










# New serializer for line items
class ProductPurchaseItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    batch_name = serializers.CharField(read_only=True)

    class Meta:
        model = ProductPurchaseItem
        fields = [
            "item_id",
            "product",
            "product_name",
            "batch_name",
            "purchase_price",
            "selling_price",
            "quantity",
            "gst",
        ]
        extra_kwargs = {
            "item_id": {"read_only": True},
        }

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than 0.")
        return value
    def validate_purchase_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Purchase price must be greater than 0.")
        return value
    def validate_selling_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Selling price must be greater than 0.")
        return value

class ProductPurchaseSerializer(serializers.ModelSerializer):
    invoice_file_url = serializers.SerializerMethodField()
    supplier_name = serializers.CharField(source='supplier.supplier_name', read_only=True)
    items = ProductPurchaseItemSerializer(many=True)

    class Meta:
        model = ProductPurchase
        fields = [
            "product_purchase_id",
            "supplier",
            "supplier_name",
            "invoice_number",
            "invoice_date",
            "invoice_file",
            "invoice_file_url",
            "created_at",
            "items",
        ]
        extra_kwargs = {
            "product_purchase_id": {"read_only": True},
            "created_at": {"read_only": True},
            "invoice_file": {"required": False, "allow_blank": True},
            "invoice_file_url": {"read_only": True},
        }



# New serializer for line items
class ProductPurchaseItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    batch_name = serializers.CharField(read_only=True)

    class Meta:
        model = ProductPurchaseItem
        fields = [
            "item_id",
            "product",
            "product_name",
            "batch_name",
            "purchase_price",
            "selling_price",
            "quantity",
            "gst",
        ]
        extra_kwargs = {
            "item_id": {"read_only": True},
        }

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than 0.")
        return value
    def validate_purchase_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Purchase price must be greater than 0.")
        return value
    def validate_selling_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Selling price must be greater than 0.")
        return value
    def get_invoice_file_url(self, obj):
        if obj.invoice_file:
            request = self.context.get('request')
            if request:
                scheme = request.scheme
                host = request.get_host()
                return f"{scheme}://{host}/media{obj.invoice_file}"
            return f"/media{obj.invoice_file}"
        return None

    def create(self, validated_data):
        items_data = validated_data.pop('items')
        purchase = ProductPurchase.objects.create(**validated_data)
        for item_data in items_data:
            ProductPurchaseItem.objects.create(product_purchase=purchase, **item_data)
        return purchase


class SupplierPaymentSerializer(serializers.ModelSerializer):
    supplier_name = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()
    batch_name = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()

    class Meta:
        model = SupplierPayment
        fields = [
            "supplier_payment_id",
            "invoice_number",
            "product_purchase",
            "supplier_name",
            "product_name",
            "batch_name",
            "amount",
            "payment_mode",
            "payment_date",
            "payment_status",
        ]
        extra_kwargs = {
            "supplier_payment_id": {"read_only": True},
            "payment_status": {"read_only": True},
        }

    def get_supplier_name(self, obj):
        return obj.product_purchase.supplier.supplier_name if obj.product_purchase and obj.product_purchase.supplier else None

    def get_product_name(self, obj):
        # If there are multiple items, this will just show the first product name (customize as needed)
        if obj.product_purchase and hasattr(obj.product_purchase, 'items'):
            items = obj.product_purchase.items.all()
            if items:
                return items[0].product.product_name
        return None

    def get_batch_name(self, obj):
        if obj.product_purchase and hasattr(obj.product_purchase, 'items'):
            items = obj.product_purchase.items.all()
            if items:
                return items[0].batch_name
        return None

    def get_payment_status(self, obj):
        return "received"

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than 0.")
        return value