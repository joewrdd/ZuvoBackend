# 🚀 Zuvo Backend - Follow Service API Testing Guide

Complete guide for testing all Follow System endpoints in Postman.

## 📋 Prerequisites

1. **Start the server:** `uvicorn main:app --reload --host 0.0.0.0 --port 8000`
2. **Base URL:** `http://localhost:8000`
3. **API Docs:** `http://localhost:8000/docs` (for reference)
4. **Required:** 2+ user accounts for testing follow relationships

---

## 🎯 SETUP: Create Test Users

Before testing follows, create at least 2 users for testing:

### **User 1 (Public Account)**

**POST** `/auth/signup`

```json
{
  "username": "alice_public",
  "email": "alice@example.com",
  "password": "Password123!",
  "confirm_password": "Password123!",
  "first_name": "Alice",
  "last_name": "Johnson",
  "private_account": false
}
```

### **User 2 (Private Account)**

**POST** `/auth/signup`

```json
{
  "username": "bob_private",
  "email": "bob@example.com",
  "password": "Password123!",
  "confirm_password": "Password123!",
  "first_name": "Bob",
  "last_name": "Smith",
  "private_account": true
}
```

**⚠️ Important:** Login as each user and save their access tokens!

---

## 👥 FOLLOW SYSTEM ENDPOINTS

### 1. **Follow User (Public Account)**

**POST** `/users/{user_id}/follow`

**URL Example:** `/users/alice-user-id-here/follow`

**Headers:**

```
Authorization: Bearer BOB_ACCESS_TOKEN_HERE
Content-Type: application/json
```

**Expected Response (200) - Immediate Follow:**

```json
{
  "success": true,
  "message": "Successfully followed user",
  "action": "followed",
  "status": "accepted",
  "counts": {
    "followers_count": 1,
    "following_count": 15,
    "pending_requests_count": 0
  }
}
```

---

### 2. **Follow User (Private Account)**

**POST** `/users/{user_id}/follow`

**URL Example:** `/users/bob-user-id-here/follow`

**Headers:**

```
Authorization: Bearer ALICE_ACCESS_TOKEN_HERE
Content-Type: application/json
```

**Expected Response (200) - Follow Request Sent:**

```json
{
  "success": true,
  "message": "Follow request sent",
  "action": "request_sent",
  "status": "pending",
  "counts": {
    "followers_count": 0,
    "following_count": 8,
    "pending_requests_count": 1
  }
}
```

---

### 3. **Unfollow User**

**DELETE** `/users/{user_id}/unfollow`

**URL Example:** `/users/alice-user-id-here/unfollow`

**Headers:**

```
Authorization: Bearer BOB_ACCESS_TOKEN_HERE
```

**Expected Response (200):**

```json
{
  "success": true,
  "message": "Successfully unfollowed user",
  "action": "unfollowed",
  "counts": {
    "followers_count": 0,
    "following_count": 14,
    "pending_requests_count": 0
  }
}
```

---

### 4. **Get User's Followers**

**GET** `/users/{user_id}/followers`

**URL Example:** `/users/alice-user-id-here/followers?skip=0&limit=20`

**Headers:**

```
Authorization: Bearer YOUR_ACCESS_TOKEN_HERE
```

**Query Parameters:**

- `skip=0` (pagination offset)
- `limit=20` (max results per page)

**Expected Response (200):**

```json
{
  "users": [
    {
      "id": "user-uuid-here",
      "username": "bob_private",
      "first_name": "Bob",
      "last_name": "Smith",
      "profile_picture_url": null,
      "verified": false,
      "private_account": true
    }
  ],
  "total": 1,
  "page": 1,
  "has_more": false
}
```

---

### 5. **Get User's Following**

**GET** `/users/{user_id}/following`

**URL Example:** `/users/bob-user-id-here/following?skip=0&limit=20`

**Headers:**

```
Authorization: Bearer YOUR_ACCESS_TOKEN_HERE
```

**Expected Response (200):**

```json
{
  "users": [
    {
      "id": "user-uuid-here",
      "username": "alice_public",
      "first_name": "Alice",
      "last_name": "Johnson",
      "profile_picture_url": "https://example.com/avatar.jpg",
      "verified": true,
      "private_account": false
    }
  ],
  "total": 1,
  "page": 1,
  "has_more": false
}
```

---

### 6. **Get Follow Requests (Private Accounts Only)**

**GET** `/users/follow-requests`

**Headers:**

```
Authorization: Bearer PRIVATE_USER_ACCESS_TOKEN_HERE
```

**Query Parameters:**

- `skip=0` (pagination offset)
- `limit=20` (max results per page)

**Expected Response (200) - With Pending Requests:**

```json
{
  "requests": [
    {
      "id": "follow-request-uuid-here",
      "follower_id": "alice-user-id-here",
      "created_at": "2024-01-20T10:30:00",
      "follower": {
        "id": "alice-user-id-here",
        "username": "alice_public",
        "first_name": "Alice",
        "last_name": "Johnson",
        "profile_picture_url": null,
        "verified": false,
        "private_account": false
      }
    }
  ],
  "total": 1,
  "page": 1,
  "has_more": false
}
```

**Expected Response (200) - Public Account (No Requests):**

```json
{
  "requests": [],
  "total": 0,
  "page": 1,
  "has_more": false
}
```

**⚠️ Save the request `id` for accept/decline tests!**

---

### 7. **Accept Follow Request**

**POST** `/users/follow-requests/{request_id}/accept`

**URL Example:** `/users/follow-requests/follow-request-uuid-here/accept`

**Headers:**

```
Authorization: Bearer PRIVATE_USER_ACCESS_TOKEN_HERE
Content-Type: application/json
```

**Expected Response (200):**

```json
{
  "success": true,
  "message": "Follow request accepted",
  "action": "accepted",
  "status": "accepted",
  "counts": {
    "followers_count": 1,
    "following_count": 8,
    "pending_requests_count": 0
  }
}
```

---

### 8. **Decline Follow Request**

**POST** `/users/follow-requests/{request_id}/decline`

**URL Example:** `/users/follow-requests/follow-request-uuid-here/decline`

**Headers:**

```
Authorization: Bearer PRIVATE_USER_ACCESS_TOKEN_HERE
Content-Type: application/json
```

**Expected Response (200):**

```json
{
  "success": true,
  "message": "Follow request declined",
  "action": "declined",
  "counts": {
    "followers_count": 0,
    "following_count": 8,
    "pending_requests_count": 0
  }
}
```

---

### 9. **Get Follow Status (Bonus Endpoint)**

**GET** `/users/{user_id}/follow-status`

**URL Example:** `/users/alice-user-id-here/follow-status`

**Headers:**

```
Authorization: Bearer BOB_ACCESS_TOKEN_HERE
```

**Expected Response (200):**

```json
{
  "is_following": true,
  "follow_status": "accepted",
  "is_followed_by": false,
  "followed_by_status": null,
  "can_view_profile": true,
  "counts": {
    "followers_count": 5,
    "following_count": 12,
    "pending_requests_count": 2
  }
}
```

---

## 🧪 COMPREHENSIVE TESTING SCENARIOS

### **Scenario 1: Public Account Follow Flow**

1. **Setup:** Login as User A (Bob), get User B's (Alice) public profile ID
2. **Follow:** `POST /users/alice-id/follow` → Immediate acceptance
3. **Verify:** `GET /users/alice-id/followers` → Bob should appear
4. **Check Status:** `GET /users/alice-id/follow-status` → `is_following: true`
5. **Unfollow:** `DELETE /users/alice-id/unfollow` → Success
6. **Verify:** `GET /users/alice-id/followers` → Empty list

### **Scenario 2: Private Account Request Flow**

1. **Setup:** Login as User A (Alice), get User B's (Bob) private profile ID
2. **Send Request:** `POST /users/bob-id/follow` → Creates pending request
3. **Check Requests:** Login as Bob, `GET /users/follow-requests` → See Alice's request
4. **Accept Request:** `POST /users/follow-requests/request-id/accept` → Creates relationship
5. **Verify:** `GET /users/bob-id/followers` → Alice should appear
6. **Check Status:** `GET /users/bob-id/follow-status` → `is_following: true`

### **Scenario 3: Private Account Decline Flow**

1. **Send Request:** Alice follows Bob (private) → Pending request
2. **Decline Request:** Bob declines → `POST /users/follow-requests/request-id/decline`
3. **Verify:** `GET /users/follow-requests` → Empty list
4. **Check Status:** Alice checks status → `follow_status: null`

### **Scenario 4: Privacy Testing**

1. **Setup:** Bob (private) with 0 followers, Alice not following
2. **Access Test:** Alice tries `GET /users/bob-id/followers` → 403 Forbidden
3. **Follow:** Alice follows Bob → Pending request
4. **Still Blocked:** Alice tries `GET /users/bob-id/followers` → 403 Forbidden
5. **Accept:** Bob accepts request
6. **Now Accessible:** Alice tries `GET /users/bob-id/followers` → 200 Success

---

## 🧪 SUGGESTED TESTING SEQUENCE

### **Phase 1: User Setup**

1. Create User A (public account) + login → Save token
2. Create User B (private account) + login → Save token
3. Optionally create User C for more complex testing

### **Phase 2: Public Account Testing**

4. A follows B (if B is public) → Test immediate acceptance
5. Check B's followers list → Verify A appears
6. Check A's following list → Verify B appears
7. Get follow status between A and B → Verify mutual status
8. A unfollows B → Test removal

### **Phase 3: Private Account Testing**

9. A follows B (if B is private) → Test request creation
10. B checks follow requests → Verify A's request appears
11. B accepts A's request → Test acceptance
12. Verify A now appears in B's followers
13. Test privacy: C cannot see B's followers (if C doesn't follow B)

### **Phase 4: Request Management**

14. C sends follow request to B → Creates new pending request
15. B checks requests → Should see C's request
16. B declines C's request → Test decline flow
17. Verify C's request is removed

### **Phase 5: Edge Cases**

18. Test self-follow attempt → Should return error
19. Test duplicate follow → Should return error
20. Test unauthorized access to private profile data
21. Test invalid user IDs → Should return 404

---

## 🔍 COMMON ERROR RESPONSES

### **400 Bad Request**

```json
{
  "detail": "Cannot follow yourself"
}
```

```json
{
  "detail": "Already following this user"
}
```

```json
{
  "detail": "Follow request already sent"
}
```

### **401 Unauthorized**

```json
{
  "detail": "Not authenticated"
}
```

### **403 Forbidden**

```json
{
  "detail": "Cannot view this user's followers"
}
```

```json
{
  "detail": "Not authorized to accept this request"
}
```

### **404 Not Found**

```json
{
  "detail": "User not found"
}
```

```json
{
  "detail": "Follow request not found"
}
```

---

## 💡 POSTMAN TESTING TIPS

### **Environment Setup**

Create Postman environment variables:

```
baseUrl: http://localhost:8000
aliceToken: {{alice_access_token}}
bobToken: {{bob_access_token}}
aliceUserId: {{alice_user_id}}
bobUserId: {{bob_user_id}}
```

### **Auto-Extract User IDs**

Add to signup request tests:

```javascript
pm.test("Save user ID", function () {
  var jsonData = pm.response.json();
  pm.environment.set("alice_user_id", jsonData.id);
});
```

### **Auto-Extract Follow Request IDs**

Add to follow request tests:

```javascript
pm.test("Save request ID", function () {
  var jsonData = pm.response.json();
  if (jsonData.requests && jsonData.requests.length > 0) {
    pm.environment.set("follow_request_id", jsonData.requests[0].id);
  }
});
```

### **Collection Organization**

```
📁 Follow System Tests
  📁 1. Setup
    - Create Alice (Public)
    - Create Bob (Private)
    - Login Alice
    - Login Bob
  📁 2. Public Account Flow
    - Follow Public User
    - Get Followers
    - Get Following
    - Unfollow User
  📁 3. Private Account Flow
    - Send Follow Request
    - Get Follow Requests
    - Accept Follow Request
    - Decline Follow Request
  📁 4. Status & Privacy
    - Get Follow Status
    - Test Privacy Controls
```

---

## 🎯 Success Indicators

✅ **Public accounts can be followed immediately**  
✅ **Private accounts require request approval**  
✅ **Follow requests appear correctly for private users**  
✅ **Accept/decline flow works properly**  
✅ **Follower/following lists respect privacy**  
✅ **Follow counts update correctly**  
✅ **Duplicate follows are prevented**  
✅ **Self-follows are blocked**  
✅ **Unauthorized access returns proper errors**  
✅ **Follow status endpoint provides complete relationship info**

---

## 🚀 Advanced Testing

### **Bulk Testing Script**

```javascript
// Test multiple follow operations
const users = ["user1-id", "user2-id", "user3-id"];
users.forEach((userId) => {
  pm.sendRequest({
    url: `${pm.environment.get("baseUrl")}/users/${userId}/follow`,
    method: "POST",
    header: {
      Authorization: `Bearer ${pm.environment.get("access_token")}`,
    },
  });
});
```

### **Load Testing**

- Test with 100+ follow relationships
- Verify pagination works correctly
- Check response times under load

---

Happy Testing! 🚀 The follow system should handle all social media relationship scenarios properly.
